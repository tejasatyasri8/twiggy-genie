"use client";

import { useEffect, useState } from "react";
import { History, RotateCcw, Sparkles } from "lucide-react";
import { getPreferences, type PreferencesResponse } from "@/lib/api";

export interface UsualChipsProps {
  onSelectPrompt: (prompt: string) => void;
  disabled?: boolean;
  refreshKey?: number;
}

interface ChipItem {
  id: string;
  label: string;
  prompt: string;
  icon: "combo" | "dish" | "restaurant";
}

function buildChips(prefs: PreferencesResponse): ChipItem[] {
  const chips: ChipItem[] = [];

  if (prefs.usual_combo) {
    chips.push({
      id: `combo-${prefs.usual_combo.restaurant_id}`,
      label: `Your usual from ${prefs.usual_combo.restaurant_name}`,
      prompt: `I'd like my usual from ${prefs.usual_combo.restaurant_name}: ${prefs.usual_combo.label}. Please add it to my cart and preview the order.`,
      icon: "combo",
    });
  }

  for (const dish of prefs.favorite_dishes.slice(0, 2)) {
    const label = `Reorder ${dish.name}`;
    chips.push({
      id: `dish-${dish.dish_id}`,
      label,
      prompt: `Reorder ${dish.name} from ${dish.restaurant_name}`,
      icon: "dish",
    });
  }

  if (chips.length < 3) {
    for (const rest of prefs.favorite_restaurants.slice(0, 2)) {
      if (
        prefs.usual_combo &&
        rest.restaurant_id === prefs.usual_combo.restaurant_id
      ) {
        continue;
      }
      chips.push({
        id: `rest-${rest.restaurant_id}`,
        label: `Menu at ${rest.name}`,
        prompt: `Show me safe dishes from ${rest.name}`,
        icon: "restaurant",
      });
      if (chips.length >= 4) break;
    }
  }

  return chips.slice(0, 4);
}

export function UsualChips({
  onSelectPrompt,
  disabled = false,
  refreshKey = 0,
}: UsualChipsProps) {
  const [prefs, setPrefs] = useState<PreferencesResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    getPreferences()
      .then((data) => {
        if (!cancelled) setPrefs(data);
      })
      .catch(() => {
        if (!cancelled) setPrefs(null);
      });

    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  if (!prefs || prefs.total_orders === 0) {
    return null;
  }

  const chips = buildChips(prefs);
  if (chips.length === 0) {
    return null;
  }

  return (
    <div
      className="flex flex-wrap items-center gap-1.5 pb-2"
      aria-label="Your usual orders"
      data-testid="usual-chips"
    >
      <span className="inline-flex items-center gap-1 pr-1 text-[11px] font-medium text-[var(--ink-muted)]">
        <History className="h-3 w-3 text-[var(--brand)]" />
        Your usual:
      </span>
      {chips.map((chip) => {
        const Icon = chip.icon === "combo" ? Sparkles : RotateCcw;
        return (
          <button
            key={chip.id}
            type="button"
            disabled={disabled}
            onClick={() => onSelectPrompt(chip.prompt)}
            className="inline-flex max-w-full items-center gap-1.5 rounded-full border border-orange-200 bg-[var(--brand-soft)] px-2.5 py-1 text-xs font-medium text-[var(--brand)] transition-colors hover:border-[var(--brand)] hover:bg-orange-100 disabled:cursor-not-allowed disabled:opacity-50"
            title={chip.prompt}
          >
            <Icon className="h-3 w-3 shrink-0" />
            <span className="truncate">{chip.label}</span>
          </button>
        );
      })}
    </div>
  );
}
