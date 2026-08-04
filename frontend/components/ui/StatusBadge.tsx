import React from "react";

export type BadgeTone = "neutral" | "success" | "warning" | "priority";

export function StatusBadge({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: BadgeTone;
}) {
  return <span className={`status-badge ${tone}`}>{children}</span>;
}
