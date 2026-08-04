"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import React, { useState } from "react";
import { PrimaryButton } from "@/components/ui/Buttons";
import { TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { InlineNotice } from "@/components/ui/States";
import { ParticipantApiError, resumeParticipant } from "@/lib/api/participants";
import {
  participantToSession,
  writeParticipantSession,
} from "@/lib/session/participant-session";

const PARTICIPANT_CODE_PATTERN = /^P-[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{8}$/;

export default function ResumeParticipantPage() {
  const router = useRouter();
  const [participantCode, setParticipantCode] = useState("");
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function submitForm(event?: React.FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const nextCode = participantCode.trim().toUpperCase();
    setParticipantCode(nextCode);

    if (!PARTICIPANT_CODE_PATTERN.test(nextCode)) {
      setError("Use the format P-ABCD2345.");
      return;
    }

    setError("");
    setIsSubmitting(true);
    try {
      const participant = await resumeParticipant({ participant_code: nextCode });
      writeParticipantSession(participantToSession(participant));
      router.push("/dashboard");
    } catch (apiError: unknown) {
      if (apiError instanceof ParticipantApiError) {
        setError(
          apiError.status === 404
            ? "No participant was found for that Participant Code."
            : apiError.message,
        );
      } else {
        setError("The participant resume API did not respond.");
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Participant session"
        title="Resume by Participant Code"
        description="Enter the code generated when this participant was created."
      />
      <SurfaceCard>
        <form className="form-stack" onSubmit={submitForm}>
          <TextInput
            error={error}
            helpText="Expected format: P-ABCD2345."
            id="participant-code"
            label="Participant Code"
            onChange={setParticipantCode}
            placeholder="P-ABCD2345"
            value={participantCode}
          />
          <div className="form-actions">
            <PrimaryButton disabled={isSubmitting} type="submit">
              {isSubmitting ? "Resuming..." : "Resume Participant"}
            </PrimaryButton>
            <Link className="text-link" href="/">
              Back to home
            </Link>
          </div>
        </form>
      </SurfaceCard>

      <InlineNotice title="Browser session">
        Resuming stores only the participant ID, display name, and code in this
        browser. It does not create a server-side session.
      </InlineNotice>
    </PageContainer>
  );
}
