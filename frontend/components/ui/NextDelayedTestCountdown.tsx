import React, { useEffect, useMemo, useRef, useState } from "react";
import type { ExperimentTask } from "@/lib/api/experiments";
import { formatJapanDateTime, parseBackendUtcDate } from "@/lib/time";

export type NextDelayedTest = {
  taskId: number;
  taskOrder: number;
  dueAt: string | null;
  readyNow: boolean;
};

export function NextDelayedTestCountdown({
  onDue,
  tasks,
}: {
  onDue: () => void;
  tasks: ExperimentTask[];
}) {
  const nextTest = useMemo(() => selectNextDelayedTest(tasks, Date.now()), [tasks]);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const hasRefreshed = useRef(false);

  useEffect(() => {
    setNowMs(Date.now());
    hasRefreshed.current = false;
    if (!nextTest || nextTest.readyNow) {
      return;
    }
    const intervalId = window.setInterval(() => {
      setNowMs(Date.now());
    }, 1000);
    return () => window.clearInterval(intervalId);
  }, [nextTest]);

  useEffect(() => {
    if (!nextTest || nextTest.readyNow || hasRefreshed.current) {
      return;
    }
    const dueMs = dueTimeMs(nextTest.dueAt);
    if (dueMs !== null && nowMs >= dueMs) {
      hasRefreshed.current = true;
      onDue();
    }
  }, [nextTest, nowMs, onDue]);

  if (!nextTest) {
    return null;
  }

  if (nextTest.readyNow) {
    return (
      <div className="next-delayed-panel" role="status">
        <p className="eyebrow">Next delayed test</p>
        <h3>Task {nextTest.taskOrder} delayed test is ready now.</h3>
        <p>{formatJapanDateTime(nextTest.dueAt)}</p>
      </div>
    );
  }

  const remainingMs = Math.max(0, (dueTimeMs(nextTest.dueAt) ?? nowMs) - nowMs);

  return (
    <div className="next-delayed-panel" role="timer" aria-live="polite">
      <p className="eyebrow">Next delayed test</p>
      <h3>Task {nextTest.taskOrder}</h3>
      <dl className="detail-list compact">
        <div>
          <dt>Available in</dt>
          <dd className="countdown-time">{formatCountdown(remainingMs)}</dd>
        </div>
        <div>
          <dt>Available at</dt>
          <dd>{formatJapanDateTime(nextTest.dueAt)}</dd>
        </div>
      </dl>
    </div>
  );
}

export function selectNextDelayedTest(
  tasks: ExperimentTask[],
  nowMs: number,
): NextDelayedTest | null {
  const ready = tasks
    .filter((task) => task.status === "due" || task.status === "testing")
    .sort(compareDueAt);
  if (ready[0]) {
    return {
      taskId: ready[0].id,
      taskOrder: ready[0].task_order,
      dueAt: ready[0].due_at,
      readyNow: true,
    };
  }

  const waiting = tasks
    .filter((task) => task.status === "waiting")
    .filter((task) => {
      const dueMs = dueTimeMs(task.due_at);
      return dueMs !== null && dueMs > nowMs;
    })
    .sort(compareDueAt);
  if (!waiting[0]) {
    return null;
  }
  return {
    taskId: waiting[0].id,
    taskOrder: waiting[0].task_order,
    dueAt: waiting[0].due_at,
    readyNow: false,
  };
}

export function formatCountdown(milliseconds: number): string {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / 1000));
  const days = Math.floor(totalSeconds / 86400);
  const hours = Math.floor((totalSeconds % 86400) / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const clock = `${pad2(hours)}:${pad2(minutes)}:${pad2(seconds)}`;
  return days > 0 ? `${days} ${days === 1 ? "day" : "days"} ${clock}` : clock;
}

function compareDueAt(first: ExperimentTask, second: ExperimentTask): number {
  return (dueTimeMs(first.due_at) ?? Number.MAX_SAFE_INTEGER) -
    (dueTimeMs(second.due_at) ?? Number.MAX_SAFE_INTEGER);
}

function dueTimeMs(value: string | null): number | null {
  if (!value) {
    return null;
  }
  const time = parseBackendUtcDate(value).getTime();
  return Number.isNaN(time) ? null : time;
}

function pad2(value: number): string {
  return value.toString().padStart(2, "0");
}
