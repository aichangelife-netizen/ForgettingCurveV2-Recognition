import React from "react";
import { PageContainer } from "@/components/ui/PageContainer";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { TaskCard } from "@/components/ui/TaskCard";

const tasks = [
  {
    taskNumber: 2,
    itemCount: 20,
    retentionInterval: "24 hours",
    status: "Delayed test due",
    statusTone: "priority" as const,
    timing: "Due now, before starting any new task",
    actionLabel: "Open Delayed Test",
    actionHref: "/tasks/demo/test",
    priority: true,
  },
  {
    taskNumber: 1,
    itemCount: 20,
    retentionInterval: "10 minutes",
    status: "Completed",
    statusTone: "success" as const,
    timing: "Finished yesterday",
    accuracy: "17 / 20",
    actionLabel: "Review Summary",
    actionHref: "/tasks/demo/waiting",
  },
  {
    taskNumber: 3,
    itemCount: 20,
    retentionInterval: "3 days",
    status: "Ready to start",
    statusTone: "neutral" as const,
    timing: "Available after due tests",
    actionLabel: "Start Study",
    actionHref: "/tasks/demo/study",
  },
  {
    taskNumber: 4,
    itemCount: 20,
    retentionInterval: "7 days",
    status: "Waiting",
    statusTone: "warning" as const,
    timing: "Delayed test opens in 6 days",
    actionLabel: "View Waiting State",
    actionHref: "/tasks/demo/waiting",
  },
  {
    taskNumber: 5,
    itemCount: 20,
    retentionInterval: "14 days",
    status: "Locked",
    statusTone: "neutral" as const,
    timing: "Unlocks after Task 3 begins",
    actionLabel: "Preview Study",
    actionHref: "/tasks/demo/study",
  },
];

export default function DemoDashboardPage() {
  return (
    <PageContainer size="wide">
      <SectionHeader
        eyebrow="Demo participant dashboard"
        title="Mina Park"
        description="Demo-only participant code P-AB12CD34. Selected language pair: Korean to English."
      />

      <div className="summary-grid" aria-label="Demo study summary counts">
        <SurfaceCard>
          <p className="eyebrow">Completed</p>
          <strong className="summary-number">1</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Learning</p>
          <strong className="summary-number">0</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Waiting</p>
          <strong className="summary-number">1</strong>
        </SurfaceCard>
        <SurfaceCard>
          <p className="eyebrow">Due</p>
          <strong className="summary-number">1</strong>
        </SurfaceCard>
      </div>

      <SurfaceCard>
        <div className="split-row">
          <div>
            <p className="eyebrow">Demo experiment</p>
            <h2>Korean to English retention study</h2>
          </div>
          <ProgressBar label="Experiment progress" max={5} value={1} />
        </div>
      </SurfaceCard>

      <section className="task-grid" aria-label="Demo experiment tasks">
        {tasks.map((task) => (
          <TaskCard key={task.taskNumber} {...task} />
        ))}
      </section>
    </PageContainer>
  );
}
