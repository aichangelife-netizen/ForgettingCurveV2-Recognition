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

type Feedback = {
  answer: string;
  correct: boolean;
};

export default function StudyPage() {
  const [cardIndex, setCardIndex] = useState(0);
  const [answer, setAnswer] = useState("");
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [consecutiveCorrect, setConsecutiveCorrect] = useState(0);
  const answerRef = useRef<HTMLInputElement | null>(null);
  const card = demoStudyCards[cardIndex];

  useEffect(() => {
    if (!feedback) {
      answerRef.current?.focus();
    }
  }, [cardIndex, feedback]);

  function submitAnswer() {
    if (feedback || !answer.trim()) {
      return;
    }

    const correct =
      answer.trim().toLowerCase() === card.canonicalTargetText.toLowerCase();
    setFeedback({ answer: answer.trim(), correct });
    setConsecutiveCorrect((current) => (correct ? current + 1 : 0));
  }

  function continueStudy() {
    setFeedback(null);
    setAnswer("");
    setCardIndex((current) => (current + 1) % demoStudyCards.length);
  }

  return (
    <PageContainer size="narrow">
      <SectionHeader
        eyebrow="Task 3 study"
        title="Korean to English"
        description="One card at a time. Submit an answer, read feedback, then continue."
      />
      <SurfaceCard className="study-card">
        <div className="study-meta">
          <StatusBadge>Learning</StatusBadge>
          <span>Task 3</span>
        </div>
        <ProgressBar
          label="Card progress"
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
            if (feedback) {
              continueStudy();
            } else {
              submitAnswer();
            }
          }}
        >
          <TextInput
            id="study-answer"
            inputRef={answerRef}
            label="Target-language answer"
            onChange={setAnswer}
            onEnter={feedback ? continueStudy : submitAnswer}
            placeholder="Type the English answer"
            value={answer}
          />
          {feedback ? (
            <div
              className={`feedback-panel ${feedback.correct ? "correct" : "incorrect"}`}
              role="status"
            >
              <strong>{feedback.correct ? "Correct" : "Incorrect"}</strong>
              <span>Your answer: {feedback.answer}</span>
              <span>Canonical answer: {card.canonicalTargetText}</span>
              <span>Consecutive correct: {consecutiveCorrect}</span>
            </div>
          ) : null}
          <PrimaryButton type="submit">
            {feedback ? "Continue" : "Submit"}
          </PrimaryButton>
        </form>
      </SurfaceCard>
    </PageContainer>
  );
}
