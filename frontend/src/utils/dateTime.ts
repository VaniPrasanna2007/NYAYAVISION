export const IST_TIMEZONE = 'Asia/Kolkata';

const DATE_ONLY_REGEX = /^\d{4}-\d{2}-\d{2}$/;
const HAS_TZ_REGEX = /(?:Z|[+-]\d{2}(?::?\d{2})?)$/i;

export function isDateOnlyString(value: unknown): value is string {
  return typeof value === 'string' && DATE_ONLY_REGEX.test(value.trim());
}

/**
 * Parse a backend timestamp string or Date as UTC.
 * Naive ISO timestamps (without Z or offset) are interpreted strictly as UTC
 * so browser-local timezones never shift timestamps twice or misread UTC as local.
 */
export function parseUtcTimestamp(value?: string | Date | null): Date | null {
  if (!value) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  if (typeof value !== 'string') return null;

  const trimmed = value.trim();
  if (!trimmed || DATE_ONLY_REGEX.test(trimmed)) return null;

  let normalized = trimmed;
  if (normalized.endsWith(' UTC')) {
    normalized = `${normalized.slice(0, -4).trim()}Z`;
  }
  if (/^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}/.test(normalized)) {
    normalized = normalized.replace(' ', 'T');
  }
  if (!HAS_TZ_REGEX.test(normalized)) {
    normalized = `${normalized}Z`;
  }

  const dt = new Date(normalized);
  return Number.isNaN(dt.getTime()) ? null : dt;
}

function formatDateOnly(isoDateStr: string): string {
  const [yStr, mStr, dStr] = isoDateStr.trim().split('-');
  const y = Number(yStr);
  const m = Number(mStr);
  const d = Number(dStr);
  if (!y || !m || !d) return isoDateStr;
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (Number.isNaN(dt.getTime())) return isoDateStr;
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'UTC',
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(dt);
}

/**
 * Format a UTC timestamp in Asia/Kolkata (IST, UTC+05:30).
 * Date-only YYYY-MM-DD strings render as calendar dates without timezone shifting.
 */
export function formatIstDateTime(
  value?: string | Date | null,
  options?: { includeSeconds?: boolean; includeZone?: boolean; fallback?: string },
): string {
  const fallback = options?.fallback ?? '—';
  if (!value) return fallback;
  if (isDateOnlyString(value)) {
    return formatDateOnly(value);
  }
  const dt = parseUtcTimestamp(value);
  if (!dt) return fallback;

  const formatted = new Intl.DateTimeFormat('en-IN', {
    timeZone: IST_TIMEZONE,
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    ...(options?.includeSeconds ? { second: '2-digit' } : {}),
    hour12: true,
  })
    .format(dt)
    .replace(/\b(am|pm)\b/gi, (m) => m.toUpperCase());

  return options?.includeZone === false ? formatted : `${formatted} IST`;
}

/**
 * Format a UTC timestamp or YYYY-MM-DD string as a calendar date in Asia/Kolkata (IST).
 */
export function formatIstDate(value?: string | Date | null, fallback = '—'): string {
  if (!value) return fallback;
  if (isDateOnlyString(value)) {
    return formatDateOnly(value);
  }
  const dt = parseUtcTimestamp(value);
  if (!dt) return fallback;
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: IST_TIMEZONE,
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(dt);
}

/**
 * Format time of day in Asia/Kolkata (IST).
 */
export function formatIstTime(
  value?: string | Date | null,
  options?: { includeSeconds?: boolean; includeZone?: boolean; fallback?: string },
): string {
  const fallback = options?.fallback ?? '—';
  if (!value || isDateOnlyString(value)) return fallback;
  const dt = parseUtcTimestamp(value);
  if (!dt) return fallback;
  const formatted = new Intl.DateTimeFormat('en-IN', {
    timeZone: IST_TIMEZONE,
    hour: '2-digit',
    minute: '2-digit',
    ...(options?.includeSeconds ? { second: '2-digit' } : {}),
    hour12: true,
  })
    .format(dt)
    .replace(/\b(am|pm)\b/gi, (m) => m.toUpperCase());

  return options?.includeZone === false ? formatted : `${formatted} IST`;
}

/**
 * Return 'YYYY-MM-DD' calendar date in Asia/Kolkata.
 */
export function getIstCalendarDateKey(value?: string | Date | null): string | null {
  if (!value) return null;
  if (isDateOnlyString(value)) return value.trim();
  const dt = parseUtcTimestamp(value);
  if (!dt) return null;
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: IST_TIMEZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(dt);
}

export type IstDayBucket = 'Today' | 'Yesterday' | 'Previous 7 Days' | 'Older';

/**
 * Group timestamps into Today / Yesterday / Previous 7 Days / Older
 * strictly aligned to Asia/Kolkata midnight boundaries.
 */
export function getIstDayBucket(
  value?: string | Date | null,
  referenceNow: Date = new Date(),
): IstDayBucket {
  const itemKey = getIstCalendarDateKey(value);
  const todayKey = getIstCalendarDateKey(referenceNow);
  if (!itemKey || !todayKey) return 'Older';

  const [iy, im, id] = itemKey.split('-').map(Number);
  const [ty, tm, td] = todayKey.split('-').map(Number);
  const itemUtcDays = Math.floor(Date.UTC(iy, im - 1, id) / 86_400_000);
  const todayUtcDays = Math.floor(Date.UTC(ty, tm - 1, td) / 86_400_000);
  const diffDays = todayUtcDays - itemUtcDays;

  if (diffDays <= 0) return 'Today';
  if (diffDays === 1) return 'Yesterday';
  if (diffDays <= 7) return 'Previous 7 Days';
  return 'Older';
}
