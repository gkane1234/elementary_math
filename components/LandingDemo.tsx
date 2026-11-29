"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { QuestionDiagramFromMetadata } from "@/components/QuestionDiagram";
import { QuestionGraphFromMetadata } from "@/components/QuestionGraph";
import { QuestionPrompt } from "@/components/QuestionPrompt";
import { generateFromSections } from "@/lib/api";
import { collapseRedundantLeftGroups } from "@/lib/latex";
import { formatDifficulty } from "@/lib/landing";
import {
  DEMO_DIFFICULTY_MAX,
  DEMO_DIFFICULTY_MIN,
  DEMO_QUESTION_COUNT,
  DEMO_WORKSHEET_TITLE,
  clampDemoDifficulty,
  defaultDemoDifficulties,
  demoGeneratorHref,
  demoSectionsRequest,
  demoSheetSchedule,
  freshDemoRngSeed,
  pickDemoSheet,
  type DemoSlot,
} from "@/lib/landing-demo";
import { formatTopicLabel } from "@/lib/topic-labels";
import type { Question } from "@/lib/types";

type LoadSpec = {
  slots: DemoSlot[];
  rngSeed: number;
};

const DIFFICULTY_OPTIONS = Array.from(
  { length: DEMO_DIFFICULTY_MAX - DEMO_DIFFICULTY_MIN + 1 },
  (_, index) => DEMO_DIFFICULTY_MIN + index,
);

function sentDifficulty(question: Question): number | null {
  const settings = question.metadata?.generation_settings;
  if (settings && typeof settings === "object" && "difficulty" in settings) {
    const value = (settings as { difficulty?: unknown }).difficulty;
    if (typeof value === "number") return value;
  }
  return null;
}

function sameTypeIds(left: readonly DemoSlot[], right: readonly DemoSlot[]): boolean {
  return (
    left.length === right.length &&
    left.every((slot, index) => slot.type.id === right[index]?.type.id)
  );
}

function sheetStatus(spec: LoadSpec): string {
  const defaults = defaultDemoDifficulties();
  const easyToHard = spec.slots.every((slot, index) => slot.difficulty === defaults[index]);
  return easyToHard
    ? "Five question types, one each. Easy to hard."
    : "Five question types, one each.";
}

export function LandingDemo() {
  const [spec, setSpec] = useState<LoadSpec | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState("Picking a worksheet…");
  const [typeNames, setTypeNames] = useState<Record<string, string>>({});
  const requestId = useRef(0);
  const specRef = useRef<LoadSpec | null>(null);

  const load = useCallback(async (next: LoadSpec, message: string) => {
    const previous = specRef.current;
    const id = ++requestId.current;
    setStatus(message);
    setBusy(true);
    setError(null);
    if (!previous || !sameTypeIds(previous.slots, next.slots)) {
      setQuestions([]);
    }
    setSpec(next);
    specRef.current = next;
    try {
      const result = await generateFromSections(demoSectionsRequest(next.slots, next.rngSeed));
      if (id !== requestId.current) return;
      setQuestions((result.questions ?? []).slice(0, DEMO_QUESTION_COUNT));
      setStatus(sheetStatus(next));
    } catch (err) {
      if (id !== requestId.current) return;
      if (previous) {
        setSpec(previous);
        specRef.current = previous;
      }
      setError(err instanceof Error ? err.message : "Generation failed");
      setStatus("Could not generate this sheet.");
    } finally {
      if (id === requestId.current) setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load(
      { slots: pickDemoSheet(), rngSeed: freshDemoRngSeed() },
      "Picking a worksheet…",
    );
  }, [load]);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/question-types", { cache: "no-store" })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (cancelled || !data?.types) return;
        const names: Record<string, string> = {};
        for (const type of data.types) {
          if (type?.id && type?.name) names[type.id] = type.name;
        }
        setTypeNames(names);
      })
      .catch(() => {
        /* humanized type ids still label the questions */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function setSlotDifficulty(index: number, difficulty: number) {
    if (!spec || busy) return;
    const current = spec.slots[index];
    if (!current || current.difficulty === difficulty) return;
    const slots = spec.slots.map((slot, slotIndex) =>
      slotIndex === index ? { ...slot, difficulty } : slot,
    );
    void load(
      { slots, rngSeed: spec.rngSeed },
      `Updating ${current.type.name} to D ${formatDifficulty(difficulty)}…`,
    );
  }

  const difficulties = spec?.slots.map((slot) => slot.difficulty) ?? [];
  const difficultyMin = difficulties.length > 0 ? Math.min(...difficulties) : null;
  const difficultyMax = difficulties.length > 0 ? Math.max(...difficulties) : null;
  const rangeLabel =
    difficultyMin == null || difficultyMax == null
      ? ""
      : difficultyMin === difficultyMax
        ? `D ${formatDifficulty(difficultyMin)}`
        : `D ${formatDifficulty(difficultyMin)}\u2013${formatDifficulty(difficultyMax)}`;

  return (
    <figure
      className="landing-sheet"
      data-demo-types={spec ? spec.slots.map((slot) => slot.type.id).join(",") : ""}
      data-demo-difficulties={spec ? spec.slots.map((slot) => slot.difficulty).join(",") : ""}
      data-demo-seed={spec ? String(spec.rngSeed) : ""}
      data-demo-busy={busy ? "1" : "0"}
      aria-busy={busy}
    >
      <figcaption className="landing-sheet-top">
        <div>
          <p className="landing-sheet-title">{DEMO_WORKSHEET_TITLE}</p>
          <p className="landing-sheet-note" aria-live="polite">
            {status}
          </p>
        </div>
        {spec && rangeLabel ? (
          <span className={`gallery-badge gallery-badge--${demoSheetSchedule(difficulties)}`}>
            {rangeLabel}
          </span>
        ) : null}
      </figcaption>

      {error ? <p className="error">{error}</p> : null}

      <ol className={busy && questions.length > 0 ? "landing-questions is-loading" : "landing-questions"}>
        {questions.map((question, index) => {
          const slot = spec?.slots[index];
          const difficulty = sentDifficulty(question);
          const prompt = collapseRedundantLeftGroups(question.prompt_latex || question.prompt_text);
          const topicName =
            typeNames[question.topic] ??
            (slot && question.topic === slot.type.id ? slot.type.name : undefined);
          return (
            <li
              key={question.id || index}
              className="landing-question"
              data-latex={prompt}
              data-question-topic={question.topic}
              data-generated-difficulty={difficulty ?? ""}
            >
              <div className="landing-question-prompt">
                <QuestionPrompt content={prompt} />
                <QuestionGraphFromMetadata metadata={question.metadata} />
                <QuestionDiagramFromMetadata metadata={question.metadata} />
              </div>
              <p className="landing-question-meta">
                <span>{formatTopicLabel(question.topic, topicName)}</span>
                {slot ? (
                  <label className="landing-difficulty">
                    <span>D</span>
                    <select
                      aria-label={`Difficulty for ${slot.type.name}`}
                      value={slot.difficulty}
                      disabled={busy}
                      onChange={(event) => {
                        setSlotDifficulty(index, clampDemoDifficulty(Number(event.target.value)));
                      }}
                    >
                      {DIFFICULTY_OPTIONS.map((option) => (
                        <option key={option} value={option}>
                          {option}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
              </p>
            </li>
          );
        })}
      </ol>

      <div className="landing-demo-controls">
        <button
          type="button"
          onClick={() => {
            if (busy) return;
            void load(
              {
                slots: pickDemoSheet(spec?.slots.map((slot) => slot.type.id) ?? []),
                rngSeed: freshDemoRngSeed(),
              },
              "Picking a new worksheet…",
            );
          }}
          disabled={busy}
        >
          New worksheet
        </button>
        <button
          type="button"
          onClick={() => {
            if (!spec || busy) return;
            void load(
              { slots: spec.slots, rngSeed: freshDemoRngSeed() },
              "Generating new questions…",
            );
          }}
          disabled={busy || !spec}
        >
          New questions
        </button>
      </div>

      {spec ? (
        <p className="landing-sheet-link">
          <Link href={demoGeneratorHref(spec.slots, spec.rngSeed)}>Open in the generator</Link>
        </p>
      ) : null}
    </figure>
  );
}
