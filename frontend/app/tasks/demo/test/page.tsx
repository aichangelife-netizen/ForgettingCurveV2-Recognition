"use client";

import React, { useEffect, useRef, useState } from "react";
import { PrimaryButton } from "@/components/ui/Buttons";
import { TextInput } from "@/components/ui/Inputs";
import { PageContainer } from "@/components/ui/PageContainer";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { demoStudyCards } from "@/lib/demo/study-cards";

export default function DelayedTestPage() {
  const [cardIndex, setCardIndex] = useState(0);
  const [answer, setAnswer] = useState("");
  const [recorded, setRecorded] = useState(false);
  const answerRef = useRef<HTMLInputElement | null>(null);
  const card = demoStudyCards[cardIndex];

  useEffect(() => {
    if (!recorded) {
      answerRef.current?.focus();
    }
  }, [cardIndex, recorded]);

  function submitResponse() {
    if (!recorded && answer.trim()) {
      setRecorded(true);
    }
  }

  function continueTest() {
    setRecorded(false);
    setAnswer("");
    setCardIndex((current) => (current + 1) % demoStudyCards.length);
  }

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Task 2 delayed test"
        title="Korean to English"
        description="Delayed tests record responses without revealing immediate correctness."
      />
      <SurfaceCard className="study-card">
        <div className="study-meta">
          <StatusBadge tone="priority">Delayed test due</StatusBadge>
          <span>Task 2</span>
        </div>
        <ProgressBar
          label="Delayed test progress"
          max={demoStudyCards.length}
          value={cardIndex + 1}
        />
        <div className="prompt-card" aria-label="Source-language word">
          {card.sourceText}
        </div>

        <form
          className="form-stack"
          onSubmit={(event) => {
            event.preventDefault();
            if (recorded) {
              continueTest();
            } else {
              submitResponse();
            }
          }}
        >
          <TextInput
            id="delayed-answer"
            inputRef={answerRef}
            label="Target-language answer"
            onChange={setAnswer}
            onEnter={recorded ? continueTest : submitResponse}
            placeholder="Type your answer"
            value={answer}
          />
          {recorded ? (
            <div className="feedback-panel neutral" role="status">
              <strong>Response recorded</strong>
              <span>Continue to the next delayed item.</span>
            </div>
          ) : null}
          <PrimaryButton type="submit">{recorded ? "Continue" : "Submit"}</PrimaryButton>
        </form>
      </SurfaceCard>
    </PageContainer>
  );
}
