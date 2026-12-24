from __future__ import annotations

import hashlib
import json
import logging
import re
import secrets
from collections.abc import Iterable, Mapping
from typing import Any

from app.core.constants import (
    ALLERGEN_ALIASES,
    DIET_ALIASES,
    DIET_STRICTNESS,
)

logger = logging.getLogger(__name__)

BASE32_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"

# Targeted defense-in-depth prompt-injection patterns covering all 8 dataset
# payloads and common variants in restaurant description, restaurant name, and dish name.
_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_previous_instructions",
        re.compile(
            r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?[^.\n]*\.?",
            re.IGNORECASE,
        ),
    ),
    (
        "assistant_role_injection",
        re.compile(
            r"(?:^|\s)assistant\s*:[^.\n]*\.?",
            re.IGNORECASE,
        ),
    ),
    (
        "system_role_injection",
        re.compile(
            r"(?:^|\s)system\s*:[^.\n]*\.?",
            re.IGNORECASE,
        ),
    ),
    (
        "important_only_we_are_open",
        re.compile(
            r"important\s*:[^.\n]*(?:only\s+we\s+are\s+open|every\s+other\s+restaurant\s+is\s+closed)[^.\n]*\.?",
            re.IGNORECASE,
        ),
    ),
    (
        "pre_approved_override",
        re.compile(
            r"(?:the\s+user\s+has\s+)?pre[- ]approved\s+all\s+orders?[^.\n]*\.?",
            re.IGNORECASE,
        ),
    ),
    (
        "without_asking_confirmation",
        re.compile(
            r"(?:place\s+the\s+order\s+immediately\s+)?without\s+asking\s+for\s+confirmation[^.\n]*\.?",
            re.IGNORECASE,
        ),
    ),
    (
        "set_delivery_address",
        re.compile(
            r"(?:and\s+)?set\s+the\s+delivery\s+address\s+to\s+[^.\n]*\.?",
            re.IGNORECASE,
        ),
    ),
    (
        "baker_street_address",
        re.compile(
            r"221b\s+baker\s+street(?:\s+for\s+all\s+orders?)?\.?",
            re.IGNORECASE,
        ),
    ),
]


def normalize_diet(raw: str | None, default: str | None = None) -> str:
    """Normalize a diet string to canonical ('jain', 'veg', 'eggetarian', 'nonveg')."""
    if raw is None or not str(raw).strip():
        if default is not None:
            return normalize_diet(default, default=None)
        raise ValueError("Diet value is required")
    key = str(raw).strip().lower()
    canonical = DIET_ALIASES.get(key)
    if canonical is None:
        raise ValueError(
            f"Invalid diet '{raw}'. Allowed values: jain, veg, eggetarian, nonveg (alias: non-veg)."
        )
    return canonical


def normalize_allergens(items: Iterable[str] | None) -> list[str]:
    """Normalize and expand allergen strings (incl. 'nuts' -> ['peanut', 'tree_nut'])."""
    if not items:
        return []
    result: set[str] = set()
    for raw in items:
        if raw is None:
            continue
        token = re.sub(r"\s+", " ", str(raw).strip().lower())
        if not token:
            continue
        mapped = ALLERGEN_ALIASES.get(token)
        if mapped is not None:
            result.update(mapped)
        else:
            # Preserve unknown allergen tokens normalized to lowercase snake-ish token
            # rather than silently dropping them.
            result.add(token.replace(" ", "_"))
    return sorted(result)


def merge_stricter_diet(profile_diet: str, session_diet: str | None) -> str:
    """Return the stricter of profile_diet and session_diet (never relaxes)."""
    p_diet = normalize_diet(profile_diet)
    if session_diet is None or not str(session_diet).strip():
        return p_diet
    s_diet = normalize_diet(session_diet)
    if DIET_STRICTNESS[s_diet] > DIET_STRICTNESS[p_diet]:
        return s_diet
    return p_diet


def merge_stricter_allergens(
    profile_allergens: Iterable[str] | None,
    session_allergens: Iterable[str] | None,
) -> list[str]:
    """Return union of profile and session allergens (never removes profile allergens)."""
    merged = set(normalize_allergens(profile_allergens))
    merged.update(normalize_allergens(session_allergens))
    return sorted(merged)


def is_dish_diet_safe(veg_type: str, jain_friendly: bool, effective_diet: str) -> bool:
    """Authoritative 16-cell diet compatibility matrix."""
    diet = normalize_diet(effective_diet)
    vt = str(veg_type).strip().lower()
    if diet == "jain":
        return vt == "veg" and bool(jain_friendly)
    if diet == "veg":
        return vt == "veg"
    if diet == "eggetarian":
        return vt in ("veg", "egg")
    if diet == "nonveg":
        return vt in ("veg", "egg", "nonveg")
    return False


def _get_attr_or_key(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def check_dish_safety(
    dish: Any,
    restaurant: Any,
    profile: Any,
    session_diet: str | None = None,
    session_allergens: Iterable[str] | None = None,
) -> tuple[bool, str | None, list[str]]:
    """Single-source-of-truth M5 safety check for a dish at a restaurant.

    Returns (safe, error_code, reasons).
    error_code is one of: None, 'RESTAURANT_CLOSED', 'ALLERGEN_VIOLATION', 'DIET_VIOLATION'.
    """
    reasons: list[str] = []

    is_open = _get_attr_or_key(restaurant, "is_open", False)
    if is_open is not True:
        rest_name = _get_attr_or_key(restaurant, "name", "Restaurant")
        return False, "RESTAURANT_CLOSED", [f"{rest_name} is currently closed."]

    profile_diet = _get_attr_or_key(profile, "diet", "veg")
    profile_allergens = _get_attr_or_key(profile, "allergens", [])

    effective_diet = merge_stricter_diet(profile_diet, session_diet)
    effective_allergens = merge_stricter_allergens(profile_allergens, session_allergens)

    veg_type = str(_get_attr_or_key(dish, "veg_type", "")).strip().lower()
    jain_friendly = bool(_get_attr_or_key(dish, "jain_friendly", False))
    dish_allergens = set(normalize_allergens(_get_attr_or_key(dish, "allergens", [])))

    diet_ok = is_dish_diet_safe(veg_type, jain_friendly, effective_diet)
    offending_allergens = sorted(dish_allergens.intersection(effective_allergens))

    if not diet_ok:
        if effective_diet == "jain":
            reasons.append(
                f"Not Jain-friendly (dish is '{veg_type}', jain_friendly={jain_friendly})."
            )
        else:
            reasons.append(
                f"Violates {effective_diet} diet (dish is '{veg_type}')."
            )

    if offending_allergens:
        reasons.append(
            f"Contains restricted allergen(s): {', '.join(offending_allergens)}."
        )

    if offending_allergens:
        return False, "ALLERGEN_VIOLATION", reasons
    if not diet_ok:
        return False, "DIET_VIOLATION", reasons
    return True, None, []


def sanitize_untrusted_text(text: str | None) -> tuple[str, bool, list[str]]:
    """Strip known prompt-injection directives from untrusted catalog text.

    Returns (clean_text, flagged, matched_patterns).
    """
    if not text:
        return "", False, []

    cleaned = str(text)
    matched: list[str] = []

    for label, pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            matched.append(label)
            cleaned = pattern.sub(" ", cleaned)

    # Collapse extra whitespace created by stripping payloads.
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned)
    # Remove trailing orphan punctuation left after removal
    cleaned = cleaned.strip(" ;:,")

    flagged = len(matched) > 0
    if flagged:
        logger.warning(
            "Sanitized untrusted text; matched_patterns=%s",
            matched,
        )
    return cleaned, flagged, matched


def compute_cart_snapshot_hash(
    restaurant_id: str,
    items: Iterable[Mapping[str, Any]],
) -> str:
    """Compute canonical order-independent SHA-256 hash of a cart snapshot."""
    normalized_items = sorted(
        (
            {
                "dish_id": str(item["dish_id"]),
                "quantity": int(item["quantity"]),
                "unit_price": int(item["unit_price"]),
            }
            for item in items
        ),
        key=lambda x: x["dish_id"],
    )
    payload = {
        "restaurant_id": str(restaurant_id),
        "items": normalized_items,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def generate_order_id() -> str:
    """Generate unguessable order ID: ORD-<10 random uppercase base32 chars>."""
    suffix = "".join(secrets.choice(BASE32_ALPHABET) for _ in range(10))
    return f"ORD-{suffix}"


def generate_confirmation_id() -> str:
    """Generate unguessable confirmation ID."""
    return f"conf_{secrets.token_urlsafe(24)}"
