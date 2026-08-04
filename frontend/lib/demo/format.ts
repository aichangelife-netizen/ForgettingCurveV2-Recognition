export function formatDateTime(value: string | null): string {
  if (!value) {
    return "Not completed";
  }

  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  }).format(new Date(value));
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null) {
    return "Not recorded";
  }

  if (seconds < 60) {
    return plural(seconds, "second");
  }

  if (seconds < 3600) {
    return plural(seconds / 60, "minute");
  }

  if (seconds < 86400) {
    return plural(seconds / 3600, "hour");
  }

  return plural(seconds / 86400, "day");
}

export function formatRate(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function trim(value: number): string {
  return Number.isInteger(value) ? value.toString() : value.toFixed(1);
}

function plural(value: number, unit: string): string {
  const formatted = trim(value);
  return `${formatted} ${formatted === "1" ? unit : `${unit}s`}`;
}
