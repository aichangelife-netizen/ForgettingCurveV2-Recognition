import React from "react";
import { PrimaryLinkButton } from "@/components/ui/Buttons";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { InlineNotice } from "@/components/ui/States";

export default function WaitingPage() {
  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Task 4"
        title="Waiting for delayed test"
        description="Korean to English activation review is complete."
      />
      <SurfaceCard>
        <dl className="detail-list">
          <div>
            <dt>Retention interval</dt>
            <dd>7 days</dd>
          </div>
          <div>
            <dt>Scheduled delayed-test time</dt>
            <dd>August 9, 2026 at 09:00</dd>
          </div>
          <div>
            <dt>Mock time remaining</dt>
            <dd>6 days, 11 hours</dd>
          </div>
        </dl>
        <InlineNotice title="You may leave and return">
          This prototype does not run background scheduling or notifications.
          Future stages will use server-side task timing.
        </InlineNotice>
        <div className="form-actions">
          <PrimaryLinkButton href="/dashboard">Return to Dashboard</PrimaryLinkButton>
        </div>
      </SurfaceCard>
    </PageContainer>
  );
}
