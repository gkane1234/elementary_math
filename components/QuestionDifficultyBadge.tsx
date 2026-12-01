"use client";

import { useEffect, useId, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from "react";
import {
  canNudgeQuestionDifficulty,
  difficultyHue,
  formatQuestionDifficulty,
  nudgeQuestionDifficulty,
  parseQuestionDifficultyInput,
  type DifficultyDirection,
} from "@/lib/question-difficulty";

type QuestionDifficultyBadgeProps = {
  difficulty: number | null;
  busy?: boolean;
  /** Set a new difficulty (typed value or a ±10% nudge). Omit on a read-only page. */
  onChangeDifficulty?: (difficulty: number) => void;
};

function stopControlEvent(event: MouseEvent) {
  event.stopPropagation();
}

/** Editor and on-screen preview marker. Print CSS hides `.question-difficulty-badge`. */
export function QuestionDifficultyBadge({
  difficulty,
  busy = false,
  onChangeDifficulty,
}: QuestionDifficultyBadgeProps) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const rootRef = useRef<HTMLSpanElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const inputId = useId();
  const difficultyRef = useRef(difficulty);
  difficultyRef.current = difficulty;
  const editable = onChangeDifficulty != null && difficulty != null && Number.isFinite(difficulty);

  useEffect(() => {
    if (difficulty == null || !Number.isFinite(difficulty)) return;
    setDraft(formatQuestionDifficulty(difficulty));
  }, [difficulty]);

  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    inputRef.current?.select();
    const discard = () => {
      const current = difficultyRef.current;
      if (current != null && Number.isFinite(current)) {
        setDraft(formatQuestionDifficulty(current));
      }
      setOpen(false);
    };
    const onPointerDown = (event: PointerEvent) => {
      if (rootRef.current?.contains(event.target as Node)) return;
      discard();
    };
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") discard();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (difficulty == null || !Number.isFinite(difficulty)) return null;
  const label = formatQuestionDifficulty(difficulty);
  const hue = difficultyHue(difficulty);
  const style = { "--difficulty-hue": String(hue) } as CSSProperties;

  const workingValue = (): number => parseQuestionDifficultyInput(draft) ?? difficulty;

  const commit = (next: number) => {
    if (!onChangeDifficulty || busy) return;
    if (next === difficulty) return;
    onChangeDifficulty(next);
  };

  const nudge = (direction: DifficultyDirection) => {
    commit(nudgeQuestionDifficulty(workingValue(), direction));
  };

  const onDraftKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    const parsed = parseQuestionDifficultyInput(draft);
    if (parsed == null) return;
    commit(parsed);
  };

  if (!editable || !open) {
    if (!editable) {
      return (
        <span
          className="question-difficulty-badge"
          data-difficulty={label}
          style={style}
          title={`Difficulty ${label}`}
          aria-label={`Difficulty ${label}`}
        >
          D {label}
        </span>
      );
    }
    return (
      <span ref={rootRef} className="question-difficulty-badge" data-difficulty={label} style={style}>
        <button
          type="button"
          className="question-difficulty-open"
          title={`Difficulty ${label}. Change it.`}
          aria-label={`Difficulty ${label}. Change difficulty`}
          aria-expanded={false}
          aria-controls={inputId}
          disabled={busy}
          draggable={false}
          onMouseDown={stopControlEvent}
          onClick={(event) => {
            stopControlEvent(event);
            setDraft(label);
            setOpen(true);
          }}
          onDragStart={(event) => {
            event.preventDefault();
            event.stopPropagation();
          }}
        >
          D {label}
        </button>
      </span>
    );
  }

  const canEasier = canNudgeQuestionDifficulty(workingValue(), "easier");
  const canHarder = canNudgeQuestionDifficulty(workingValue(), "harder");

  return (
    <span
      ref={rootRef}
      className="question-difficulty-badge is-open"
      data-difficulty={label}
      data-difficulty-editor="open"
      style={style}
    >
      <span className="question-difficulty-editor">
        <button
          type="button"
          aria-label="Decrease difficulty by 10 percent"
          title="Decrease by 10% (at least 0.5)"
          disabled={busy || !canEasier}
          draggable={false}
          onMouseDown={stopControlEvent}
          onClick={(event) => {
            stopControlEvent(event);
            nudge("easier");
          }}
        >
          −10%
        </button>
        <input
          ref={inputRef}
          id={inputId}
          className="question-difficulty-value"
          aria-label="Difficulty"
          inputMode="decimal"
          value={draft}
          disabled={busy}
          draggable={false}
          onMouseDown={(event) => event.stopPropagation()}
          onClick={(event) => event.stopPropagation()}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onDraftKeyDown}
          onDragStart={(event) => {
            event.preventDefault();
            event.stopPropagation();
          }}
        />
        <button
          type="button"
          aria-label="Increase difficulty by 10 percent"
          title="Increase by 10% (at least 0.5)"
          disabled={busy || !canHarder}
          draggable={false}
          onMouseDown={stopControlEvent}
          onClick={(event) => {
            stopControlEvent(event);
            nudge("harder");
          }}
        >
          +10%
        </button>
      </span>
    </span>
  );
}
