import React from "react";

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="empty-state">
      <h2>{title}</h2>
      <p>{description}</p>
    </div>
  );
}

export function InlineNotice({
  title,
  children,
  tone = "neutral",
}: {
  title: string;
  children: React.ReactNode;
  tone?: "neutral" | "success" | "warning";
}) {
  return (
    <div className={`inline-notice ${tone}`} role="status">
      <strong>{title}</strong>
      <span>{children}</span>
    </div>
  );
}

export function LoadingState({ label }: { label: string }) {
  return (
    <div className="state-panel loading-state" role="status" aria-live="polite">
      {label}
    </div>
  );
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="state-panel error-state" role="alert">
      <strong>Unable to load</strong>
      <span>{message}</span>
    </div>
  );
}
