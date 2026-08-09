from __future__ import annotations

import random
import re
import unicodedata

from app.db.models import ExperimentTask, ExperimentTaskItem

DONT_REMEMBER_RESPONSE = "__DONT_REMEMBER__"
RECOGNITION_ALTERNATIVE_COUNT = 4
RECOGNITION_DISTRACTOR_COUNT = 3


class RecognitionOptionsError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def normalize_answer(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    normalized = normalized.strip()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.casefold()


def is_answer_correct(user_answer: str, canonical_answer: str) -> bool:
    return normalize_answer(user_answer) == normalize_answer(canonical_answer)


def recognition_answer_options(
    task: ExperimentTask,
    item: ExperimentTaskItem,
    *,
    phase: str,
    sequence: int,
) -> list[str]:
    correct_answer = item.canonical_target_text_snapshot
    normalized_correct = normalize_answer(correct_answer)
    distractors = _unique_distractors(task, item, normalized_correct)
    if len(distractors) < RECOGNITION_DISTRACTOR_COUNT:
        raise RecognitionOptionsError(
            "insufficient_recognition_options",
            "Task must contain at least four unique target answers for recognition testing.",
        )

    rng = random.Random(
        ":".join(
            [
                str(task.experiment.random_seed),
                str(task.experiment_id),
                str(task.id),
                str(item.id),
                phase,
                str(sequence),
            ]
        )
    )
    selected_distractors = rng.sample(distractors, RECOGNITION_DISTRACTOR_COUNT)
    options = [correct_answer, *selected_distractors]
    rng.shuffle(options)
    return options


def validate_recognition_answer(
    user_answer: str,
    answer_options: list[str],
) -> str:
    if user_answer == DONT_REMEMBER_RESPONSE:
        return normalize_answer(user_answer)

    normalized_answer = normalize_answer(user_answer)
    if not normalized_answer:
        raise RecognitionOptionsError("empty_answer", "Answer is required.")

    normalized_options = {normalize_answer(option) for option in answer_options}
    if normalized_answer not in normalized_options:
        raise RecognitionOptionsError(
            "unrecognized_answer_option",
            "Answer was not one of the recognition options shown for this prompt.",
        )
    return normalized_answer


def _unique_distractors(
    task: ExperimentTask,
    item: ExperimentTaskItem,
    normalized_correct: str,
) -> list[str]:
    distractors_by_normalized_answer: dict[str, str] = {}
    for candidate in sorted(task.task_items, key=lambda candidate: candidate.item_order):
        if candidate.id == item.id:
            continue
        candidate_answer = candidate.canonical_target_text_snapshot
        normalized_candidate = normalize_answer(candidate_answer)
        if not normalized_candidate or normalized_candidate == normalized_correct:
            continue
        distractors_by_normalized_answer.setdefault(
            normalized_candidate,
            candidate_answer,
        )
    return list(distractors_by_normalized_answer.values())
