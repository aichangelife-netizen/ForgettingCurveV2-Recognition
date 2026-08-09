import React from "react";
import { DONT_REMEMBER_RESPONSE } from "@/lib/api/recognition";

export function RecognitionChoices({
  answerOptions,
  disabled,
  onSelect,
}: {
  answerOptions: string[];
  disabled: boolean;
  onSelect: (answer: string) => void;
}) {
  return (
    <div className="recognition-choice-set">
      <div className="recognition-options" aria-label="Answer choices">
        {answerOptions.map((option) => (
          <button
            className="button secondary recognition-option"
            disabled={disabled}
            key={option}
            onClick={() => onSelect(option)}
            type="button"
          >
            {option}
          </button>
        ))}
      </div>
      <button
        className="button secondary recognition-dont-remember"
        disabled={disabled}
        onClick={() => onSelect(DONT_REMEMBER_RESPONSE)}
        type="button"
      >
        I don&apos;t remember
      </button>
    </div>
  );
}
