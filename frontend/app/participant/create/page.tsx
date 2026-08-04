"use client";

import Link from "next/link";
import React, { useState } from "react";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { InlineNotice } from "@/components/ui/States";
import { createParticipant, ParticipantApiError, type Participant } from "@/lib/api/participants";
import {
  participantToSession,
  writeParticipantSession,
} from "@/lib/session/participant-session";

const MAX_DISPLAY_NAME_LENGTH = 120;

export default function CreateParticipantPage() {
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState("");
  const [createdParticipant, setCreatedParticipant] = useState<Participant | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [copyMessage, setCopyMessage] = useState("");

  async function submitForm(event?: React.FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const normalizedName = displayName.trim();

    if (!normalizedName) {
      setCreatedParticipant(null);
      setError("Display Name is required.");
      return;
    }

    if (normalizedName.length > MAX_DISPLAY_NAME_LENGTH) {
      setCreatedParticipant(null);
      setError(`Display Name must be ${MAX_DISPLAY_NAME_LENGTH} characters or fewer.`);
      return;
    }

    setError("");
    setCopyMessage("");
    setIsSubmitting(true);
    try {
      const participant = await createParticipant({ display_name: normalizedName });
      writeParticipantSession(participantToSession(participant));
      setCreatedParticipant(participant);
      setDisplayName(participant.display_name);
    } catch (apiError: unknown) {
      setCreatedParticipant(null);
      setError(
        apiError instanceof ParticipantApiError
          ? apiError.message
          : "The participant API did not respond.",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  async function copyParticipantCode() {
    if (!createdParticipant) {
      return;
    }
    try {
      await navigator.clipboard.writeText(createdParticipant.participant_code);
      setCopyMessage("Participant Code copied.");
    } catch {
      setCopyMessage("Could not copy the Participant Code.");
    }
  }

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Participant setup"
        title="Create New Participant"
        description="Create a local research participant. The Display Name is an alias, not an authenticated username."
      />
      <SurfaceCard>
        <form className="form-stack" onSubmit={submitForm}>
          <TextInput
            error={error}
            helpText="This name is only a participant alias, not an authenticated username."
            id="display-name"
            label="Display Name"
            onChange={setDisplayName}
            placeholder="Example: Mina"
            value={displayName}
          />
          <InlineNotice title="Participant Code">
            The backend will generate a code like P-ABCD2345. Save it so this
            participant can resume later.
          </InlineNotice>
          <div className="form-actions">
            <PrimaryButton disabled={isSubmitting} type="submit">
              {isSubmitting ? "Creating..." : "Create Participant"}
            </PrimaryButton>
            <Link className="text-link" href="/">
              Back to home
            </Link>
          </div>
        </form>
      </SurfaceCard>

      {createdParticipant ? (
        <SurfaceCard>
          <div className="participant-code-result" aria-live="polite">
            <p className="eyebrow">Save this Participant Code</p>
            <strong className="participant-code">
              {createdParticipant.participant_code}
            </strong>
            <p>
              This browser now remembers {createdParticipant.display_name}. The
              database participant remains even if this browser session is
              forgotten.
            </p>
            <div className="form-actions">
              <Link className="button primary link-button" href="/dashboard">
                Continue to Dashboard
              </Link>
              <SecondaryButton onClick={copyParticipantCode}>
                Copy Participant Code
              </SecondaryButton>
            </div>
            {copyMessage ? (
              <InlineNotice
                title={copyMessage.includes("copied") ? "Copied" : "Copy failed"}
                tone={copyMessage.includes("copied") ? "success" : "warning"}
              >
                {copyMessage}
              </InlineNotice>
            ) : null}
          </div>
        </SurfaceCard>
      ) : null}
    </PageContainer>
  );
}
