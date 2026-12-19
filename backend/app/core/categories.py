from __future__ import annotations

from typing import Dict, List, Optional, Tuple
from fastapi import HTTPException, status

ACTIVE_FOOD_CATEGORIES: List[Tuple[str, str]] = [
    ("biscuits_bakery", "Biscuits & Bakery"),
    ("chips_snacks", "Chips & Snacks"),
    ("cereals_grains", "Cereals & Grains"),
    ("packaged_drinking_water", "Packaged Drinking Water"),
    ("edible_oils", "Edible Oils"),
]

DEFAULT_FOOD_CATEGORY = "biscuits_bakery"

ACTIVE_CATEGORY_KEYS = {k for k, _ in ACTIVE_FOOD_CATEGORIES}
ACTIVE_CATEGORY_LABELS: Dict[str, str] = dict(ACTIVE_FOOD_CATEGORIES)

# Alias lookup accepting slug or exact display title (case-insensitive) ONLY for the 5 active categories
_ACTIVE_ALIAS_TO_KEY: Dict[str, str] = {}
for _k, _lbl in ACTIVE_FOOD_CATEGORIES:
    _ACTIVE_ALIAS_TO_KEY[_k.lower()] = _k
    _ACTIVE_ALIAS_TO_KEY[_lbl.lower()] = _k

# Read-only legacy labels retained strictly for displaying preserved historical database records
HISTORICAL_CATEGORY_LABELS: Dict[str, str] = {
    "retail_food": "Retail Food / Beverage (Legacy)",
    "retail_non_food": "Retail Non-Food (Legacy)",
    "cosmetics_toiletries": "Cosmetics & Toiletries (Legacy)",
    "electronics": "Electronics / Appliances (Legacy)",
    "imported_retail": "Imported Retail (Legacy)",
    "medical_devices": "Medical Devices (Legacy)",
}


def is_active_food_category(value: Optional[str]) -> bool:
    if not value:
        return False
    return value.strip().lower() in _ACTIVE_ALIAS_TO_KEY


def is_food_category(value: Optional[str]) -> bool:
    """True for all 5 active food categories as well as historical 'retail_food' records."""
    if not value:
        return False
    low = value.strip().lower()
    return low in _ACTIVE_ALIAS_TO_KEY or low in ("retail_food", "food")


def normalize_active_food_category(value: Optional[str]) -> str:
    """Validate and normalize a product category strictly against the 5 active food categories."""
    raw = (value or "").strip()
    if not raw:
        return DEFAULT_FOOD_CATEGORY
    canonical = _ACTIVE_ALIAS_TO_KEY.get(raw.lower())
    if not canonical:
        supported_desc = ", ".join(f"{lbl} ({key})" for key, lbl in ACTIVE_FOOD_CATEGORIES)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Unsupported product category '{raw}'. The current release supports only these five food categories: "
                f"{supported_desc}."
            ),
        )
    return canonical


def get_category_label(value: Optional[str]) -> str:
    if not value:
        return "Uncategorized"
    low = value.strip().lower()
    if low in _ACTIVE_ALIAS_TO_KEY:
        return ACTIVE_CATEGORY_LABELS[_ACTIVE_ALIAS_TO_KEY[low]]
    if low in HISTORICAL_CATEGORY_LABELS:
        return HISTORICAL_CATEGORY_LABELS[low]
    return value.replace("_", " ").title()


def list_active_category_options() -> List[Dict[str, str]]:
    return [{"value": k, "label": lbl} for k, lbl in ACTIVE_FOOD_CATEGORIES]
