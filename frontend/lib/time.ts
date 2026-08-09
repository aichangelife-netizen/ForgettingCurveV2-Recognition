const TIMEZONE_SUFFIX = /(Z|[+-]\d{2}:\d{2})$/i;

/**
 * Backend timestamps are stored as UTC.
 *
 * SQLite may return:
 *   2026-08-08T05:00:00
 *
 * instead of:
 *   2026-08-08T05:00:00Z
 *
 * When there is no timezone suffix, treat the value as UTC.
 */
export function parseBackendUtcDate(value: string): Date {
  const trimmed = value.trim();

  const normalized = TIMEZONE_SUFFIX.test(trimmed)
    ? trimmed
    : `${trimmed}Z`;

  return new Date(normalized);
}

export function formatJapanDateTime(
  value: string | null | undefined,
): string {
  if (!value) {
    return "Not scheduled";
  }

  const date = parseBackendUtcDate(value);

  if (Number.isNaN(date.getTime())) {
    return "Invalid date";
  }

  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Tokyo",
    hour12: true,
  }).format(date);
}