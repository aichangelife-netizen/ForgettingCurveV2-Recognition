import React from "react";
import { PrimaryLinkButton, SecondaryLinkButton } from "./Buttons";
import { StatusBadge, type BadgeTone } from "./StatusBadge";

type TaskCardProps = {
  taskNumber: number;
  itemCount: number;
  retentionInterval: string;
  status: string;
  statusTone: BadgeTone;
  timing: string;
  accuracy?: string;
  actionLabel: string;
  actionHref: string;
  priority?: boolean;
};

export function TaskCard({
  taskNumber,
  itemCount,
  retentionInterval,
  status,
  statusTone,
  timing,
  accuracy,
  actionLabel,
  actionHref,
  priority = false,
}: TaskCardProps) {
  return (
    <article className={`task-card ${priority ? "priority" : ""}`}>
      <div className="task-card-topline">
        <p className="eyebrow">Task {taskNumber}</p>
        <StatusBadge tone={statusTone}>{status}</StatusBadge>
      </div>
      <h3>{itemCount} vocabulary items</h3>
      <dl className="task-facts">
        <div>
          <dt>Retention interval</dt>
          <dd>{retentionInterval}</dd>
        </div>
        <div>
          <dt>Timing</dt>
          <dd>{timing}</dd>
        </div>
        {accuracy ? (
          <div>
            <dt>Accuracy</dt>
            <dd>{accuracy}</dd>
          </div>
        ) : null}
      </dl>
      {priority ? (
        <PrimaryLinkButton href={actionHref}>{actionLabel}</PrimaryLinkButton>
      ) : (
        <SecondaryLinkButton href={actionHref}>{actionLabel}</SecondaryLinkButton>
      )}
    </article>
  );
}
