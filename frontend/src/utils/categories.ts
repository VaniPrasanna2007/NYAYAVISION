export interface CategoryOption {
  value: string;
  label: string;
}

/**
 * Single authoritative active category list for the current NYAYA VISION
 * food-only release. Keep synchronized with backend/app/core/categories.py.
 */
export const ACTIVE_FOOD_CATEGORIES: readonly CategoryOption[] = [
  { value: 'biscuits_bakery', label: 'Biscuits & Bakery' },
  { value: 'chips_snacks', label: 'Chips & Snacks' },
  { value: 'cereals_grains', label: 'Cereals & Grains' },
  { value: 'packaged_drinking_water', label: 'Packaged Drinking Water' },
  { value: 'edible_oils', label: 'Edible Oils' },
] as const;

export const DEFAULT_FOOD_CATEGORY = 'biscuits_bakery';

export const ACTIVE_CATEGORY_LABELS: Record<string, string> = Object.fromEntries(
  ACTIVE_FOOD_CATEGORIES.map((c) => [c.value, c.label]),
);

const HISTORICAL_CATEGORY_LABELS: Record<string, string> = {
  retail_food: 'Retail Food / Beverage (Legacy)',
  retail_non_food: 'Retail Non-Food (Legacy)',
  cosmetics_toiletries: 'Cosmetics & Toiletries (Legacy)',
  electronics: 'Electronics / Appliances (Legacy)',
  imported_retail: 'Imported Retail (Legacy)',
  medical_devices: 'Medical Devices (Legacy)',
};

export function isActiveFoodCategory(value?: string | null): boolean {
  if (!value) return false;
  return value.trim().toLowerCase() in ACTIVE_CATEGORY_LABELS;
}

export function getCategoryLabel(value?: string | null): string {
  if (!value) return 'Uncategorized';
  const low = value.trim().toLowerCase();
  if (low in ACTIVE_CATEGORY_LABELS) return ACTIVE_CATEGORY_LABELS[low];
  if (low in HISTORICAL_CATEGORY_LABELS) return HISTORICAL_CATEGORY_LABELS[low];
  return value.replace(/_/g, ' ').replace(/\b\w/g, (m) => m.toUpperCase());
}
