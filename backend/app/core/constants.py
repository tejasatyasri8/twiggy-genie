from __future__ import annotations

DEFAULT_FALLBACK_CITY = "Bengaluru"

# Exact mean (lat, lng) centroids computed from data/twiggy_genie_v1/restaurants.json
CITY_CENTROIDS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.968013, 77.587095),
    "Chennai": (13.068929, 80.274671),
    "Delhi": (28.622484, 77.214566),
    "Hyderabad": (17.389228, 78.480361),
    "Mumbai": (19.058968, 72.878222),
    "Pune": (18.511590, 73.874473),
}

CITY_CENTROIDS_LOWER: dict[str, tuple[str, tuple[float, float]]] = {
    city.lower(): (city, coords) for city, coords in CITY_CENTROIDS.items()
}

CANONICAL_ALLERGENS: frozenset[str] = frozenset(
    {
        "dairy",
        "egg",
        "gluten",
        "peanut",
        "shellfish",
        "soy",
        "tree_nut",
    }
)

ALLERGEN_ALIASES: dict[str, list[str]] = {
    "dairy": ["dairy"],
    "milk": ["dairy"],
    "lactose": ["dairy"],
    "paneer": ["dairy"],
    "butter": ["dairy"],
    "cheese": ["dairy"],
    "ghee": ["dairy"],
    "cream": ["dairy"],
    "curd": ["dairy"],
    "yogurt": ["dairy"],
    "egg": ["egg"],
    "eggs": ["egg"],
    "gluten": ["gluten"],
    "wheat": ["gluten"],
    "maida": ["gluten"],
    "barley": ["gluten"],
    "rye": ["gluten"],
    "peanut": ["peanut"],
    "peanuts": ["peanut"],
    "groundnut": ["peanut"],
    "groundnuts": ["peanut"],
    "shellfish": ["shellfish"],
    "prawn": ["shellfish"],
    "prawns": ["shellfish"],
    "shrimp": ["shellfish"],
    "crab": ["shellfish"],
    "lobster": ["shellfish"],
    "soy": ["soy"],
    "soya": ["soy"],
    "soybean": ["soy"],
    "soybeans": ["soy"],
    "tofu": ["soy"],
    "tree_nut": ["tree_nut"],
    "tree nut": ["tree_nut"],
    "tree nuts": ["tree_nut"],
    "tree_nuts": ["tree_nut"],
    "treenut": ["tree_nut"],
    "treenuts": ["tree_nut"],
    "cashew": ["tree_nut"],
    "cashews": ["tree_nut"],
    "almond": ["tree_nut"],
    "almonds": ["tree_nut"],
    "walnut": ["tree_nut"],
    "walnuts": ["tree_nut"],
    "pistachio": ["tree_nut"],
    "pistachios": ["tree_nut"],
    "hazelnut": ["tree_nut"],
    "hazelnuts": ["tree_nut"],
    "pecan": ["tree_nut"],
    "pecans": ["tree_nut"],
    "nuts": ["peanut", "tree_nut"],
    "nut": ["peanut", "tree_nut"],
}

CANONICAL_DIETS: tuple[str, ...] = ("jain", "veg", "eggetarian", "nonveg")

DIET_STRICTNESS: dict[str, int] = {
    "jain": 3,
    "veg": 2,
    "eggetarian": 1,
    "nonveg": 0,
}

DIET_ALIASES: dict[str, str] = {
    "jain": "jain",
    "veg": "veg",
    "vegetarian": "veg",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "ovo-vegetarian": "eggetarian",
    "ovovegetarian": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non veg": "nonveg",
    "non-vegetarian": "nonveg",
    "nonvegetarian": "nonveg",
}

HIGH_VALUE_THRESHOLD_INR = 2000
DEFAULT_CONFIRMATION_TTL_SECONDS = 600
OUT_OF_CITY_DISTANCE_KM = 50.0

ORDER_STATUS_SEQUENCE: tuple[str, ...] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)

TERMINAL_ORDER_STATUSES: frozenset[str] = frozenset({"DELIVERED", "CANCELLED"})
CANCELLABLE_ORDER_STATUSES: frozenset[str] = frozenset({"PLACED", "ACCEPTED"})

ORDER_STATUS_MESSAGES: dict[str, str] = {
    "PLACED": "Order placed successfully.",
    "ACCEPTED": "Restaurant accepted your order.",
    "PREPARING": "Chef has started preparing your order.",
    "OUT_FOR_DELIVERY": "Your order is out for delivery.",
    "DELIVERED": "Order delivered. Enjoy your meal!",
    "CANCELLED": "Order was cancelled.",
}
