import type { CSSProperties } from "react";
import { difficultyHue, formatQuestionDifficulty } from "@/lib/question-difficulty";

type QuestionDifficultyBadgeProps = {
  difficulty: number | null;
};

/** Editor and on-screen preview marker. Print CSS hides `.question-difficulty-badge`. */
export function QuestionDifficultyBadge({ difficulty }: QuestionDifficultyBadgeProps) {
  if (difficulty == null || !Number.isFinite(difficulty)) return null;
  const label = formatQuestionDifficulty(difficulty);
  const hue = difficultyHue(difficulty);
  return (
    <span
      className="question-difficulty-badge"
      data-difficulty={label}
      style={{ "--difficulty-hue": String(hue) } as CSSProperties}
      title={`Difficulty ${label}`}
      aria-label={`Difficulty ${label}`}
    >
      D {label}
    </span>
  );
}
