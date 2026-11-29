"use client";

import Link from "next/link";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { QuestionDiagramFromMetadata } from "@/components/QuestionDiagram";
import { QuestionGraphFromMetadata } from "@/components/QuestionGraph";
import { QuestionPrompt } from "@/components/QuestionPrompt";
import {
  generateFromSections,
  generateProgressive,
  type ProgressiveGenerateResult,
  type SectionGenerateResult,
} from "@/lib/api";
import { collapseRedundantLeftGroups } from "@/lib/latex";
import { formatDifficulty } from "@/lib/landing";
import {
  DEMO_DIFFICULTY_MAX,
  DEMO_DIFFICULTY_MIN,
  clampDemoDifficulty,
  demoGeneratorHref,
  demoSectionsRequest,
  freshDemoRngSeed,
  pickDifferentGalleryEntry,
  slotsFromGeneratedSections,
  type SheetSlot,
} from "@/lib/landing-demo";
import { formatTopicLabel } from "@/lib/topic-labels";
import type { Question } from "@/lib/types";
import {
  galleryEntryRamp,
  galleryProgressiveRequest,
  listGalleryEntries,
  type GalleryEntry,
} from "@/lib/worksheet-gallery";

type LandingWorksheetValue = {
  entries: GalleryEntry[];
  entry: GalleryEntry | null;
  questions: Question[];
  slots: SheetSlot[];
  rngSeed: number | null;
  busy: boolean;
  error: string | null;
  status: string;
  typeNames: Record<string, string>;
  generatorHref: string | null;
  loadEntry: (id: string) => void;
  newWorksheet: () => void;
  newQuestions: () => void;
  setDifficulty: (index: number, difficulty: number) => void;
};

const LandingWorksheetContext = createContext<LandingWorksheetValue | null>(null);

function useLandingWorksheet(): LandingWorksheetValue {
  const value = useContext(LandingWorksheetContext);
  if (!value) {
    throw new Error("Landing worksheet is unavailable");
  }
  return value;
}

const DIFFICULTY_OPTIONS = Array.from(
  { length: DEMO_DIFFICULTY_MAX - DEMO_DIFFICULTY_MIN + 1 },
  (_, index) => DEMO_DIFFICULTY_MIN + index,
);

function sentDifficulty(question: Question): number | null {
  const settings = question.metadata?.generation_settings;
  if (settings && typeof settings === "object" && "difficulty" in settings) {
    const value = (settings as { difficulty?: unknown }).difficulty;
    if (typeof value === "number" && Number.isFinite(value)) return value;
  }
  return null;
}

function difficultyChoices(current: number): number[] {
  const choices = new Set<number>(DIFFICULTY_OPTIONS);
  if (Number.isFinite(current)) choices.add(current);
  return [...choices].sort((left, right) => left - right);
}

function difficultyValue(value: number): string {
  const rounded = Math.round(value * 10000) / 10000;
  return String(rounded);
}

function diagramKey(metadata: Question["metadata"]): string {
  const svg =
    metadata && typeof metadata.diagram_svg === "string" ? metadata.diagram_svg : "";
  let hash = 0;
  for (let index = 0; index < svg.length; index += 1) {
    hash = (hash * 31 + svg.charCodeAt(index)) >>> 0;
  }
  return hash.toString(16);
}

function slotsFromResult(result: ProgressiveGenerateResult | SectionGenerateResult): SheetSlot[] {
  if (result.sections?.length) return slotsFromGeneratedSections(result.sections);
  return (result.questions ?? []).map((question, index) => ({
    typeId: question.topic,
    difficulty:
      sentDifficulty(question) ??
      (result as ProgressiveGenerateResult).progressive?.difficulties?.[index] ??
      0,
    seed: null,
  }));
}

export function LandingWorksheetProvider({ children }: { children: ReactNode }) {
  const entries = useMemo(() => listGalleryEntries(), []);
  const [entry, setEntry] = useState<GalleryEntry | null>(null);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [slots, setSlots] = useState<SheetSlot[]>([]);
  const [rngSeed, setRngSeed] = useState<number | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState("Opening a worksheet…");
  const [typeNames, setTypeNames] = useState<Record<string, string>>({});
  const requestId = useRef(0);
  const entryRef = useRef<GalleryEntry | null>(null);
  const slotsRef = useRef<SheetSlot[]>([]);
  const questionsRef = useRef<Question[]>([]);
  const rngRef = useRef<number | null>(null);

  const apply = useCallback(
    (nextEntry: GalleryEntry, nextSeed: number, nextQuestions: Question[], nextSlots: SheetSlot[]) => {
      entryRef.current = nextEntry;
      slotsRef.current = nextSlots;
      questionsRef.current = nextQuestions;
      rngRef.current = nextSeed;
      setEntry(nextEntry);
      setRngSeed(nextSeed);
      setQuestions(nextQuestions);
      setSlots(nextSlots);
    },
    [],
  );

  const loadTemplate = useCallback(
    async (nextEntry: GalleryEntry, nextSeed: number, message: string) => {
      const previous = {
        entry: entryRef.current,
        seed: rngRef.current,
        questions: questionsRef.current,
        slots: slotsRef.current,
      };
      const id = ++requestId.current;
      setStatus(message);
      setBusy(true);
      setError(null);
      if (previous.entry?.id !== nextEntry.id) setQuestions([]);
      setEntry(nextEntry);
      entryRef.current = nextEntry;
      setRngSeed(nextSeed);
      rngRef.current = nextSeed;
      try {
        const result = await generateProgressive(galleryProgressiveRequest(nextEntry, nextSeed));
        if (id !== requestId.current) return;
        const nextSlots = slotsFromResult(result);
        apply(nextEntry, nextSeed, result.questions ?? [], nextSlots);
        setStatus(`${nextEntry.course} · ${nextEntry.lesson}`);
      } catch (err) {
        if (id !== requestId.current) return;
        if (previous.entry) {
          apply(previous.entry, previous.seed ?? nextSeed, previous.questions, previous.slots);
        }
        setError(err instanceof Error ? err.message : "Generation failed");
        setStatus("Could not generate this sheet.");
      } finally {
        if (id === requestId.current) setBusy(false);
      }
    },
    [apply],
  );

  const setDifficulty = useCallback(
    async (index: number, difficulty: number) => {
      const currentEntry = entryRef.current;
      const currentSlots = slotsRef.current;
      const currentSeed = rngRef.current;
      const slot = currentSlots[index];
      if (!currentEntry || !slot || busy) return;
      if (Math.abs(slot.difficulty - difficulty) < 1e-4) return;
      const nextSlots = currentSlots.map((item, slotIndex) =>
        slotIndex === index ? { ...item, difficulty } : item,
      );
      const previousSlots = currentSlots;
      const previousQuestions = questionsRef.current;
      const id = ++requestId.current;
      slotsRef.current = nextSlots;
      setSlots(nextSlots);
      setStatus(`Updating question ${index + 1} to D ${formatDifficulty(difficulty)}…`);
      setBusy(true);
      setError(null);
      try {
        const result = await generateFromSections(
          demoSectionsRequest(currentEntry.title, nextSlots),
        );
        if (id !== requestId.current) return;
        const echoed = result.sections?.length ? slotsFromGeneratedSections(result.sections) : nextSlots;
        apply(currentEntry, currentSeed ?? 0, result.questions ?? [], echoed);
        setStatus(`${currentEntry.course} · ${currentEntry.lesson}`);
      } catch (err) {
        if (id !== requestId.current) return;
        slotsRef.current = previousSlots;
        questionsRef.current = previousQuestions;
        setSlots(previousSlots);
        setQuestions(previousQuestions);
        setError(err instanceof Error ? err.message : "Generation failed");
        setStatus("Could not update that difficulty.");
      } finally {
        if (id === requestId.current) setBusy(false);
      }
    },
    [apply, busy],
  );

  useEffect(() => {
    if (entries.length === 0) {
      setBusy(false);
      setStatus("No saved worksheets.");
      return;
    }
    void loadTemplate(pickDifferentGalleryEntry(entries), freshDemoRngSeed(), "Opening a worksheet…");
  }, [entries, loadTemplate]);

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

  const generatorHref =
    entry && rngSeed != null && slots.length > 0
      ? demoGeneratorHref(entry.title, rngSeed, slots)
      : null;

  const value: LandingWorksheetValue = {
    entries,
    entry,
    questions,
    slots,
    rngSeed,
    busy,
    error,
    status,
    typeNames,
    generatorHref,
    loadEntry: (id: string) => {
      if (busy) return;
      const next = entries.find((item) => item.id === id);
      if (!next || next.id === entry?.id) return;
      document.querySelector(".landing-sheet")?.scrollIntoView({ block: "start" });
      void loadTemplate(next, freshDemoRngSeed(), `Opening ${next.title}…`);
    },
    newWorksheet: () => {
      if (busy || entries.length === 0) return;
      const next = pickDifferentGalleryEntry(entries, entry?.id);
      void loadTemplate(next, freshDemoRngSeed(), "Picking a new worksheet…");
    },
    newQuestions: () => {
      if (busy || !entry) return;
      void loadTemplate(entry, freshDemoRngSeed(), "Generating new questions…");
    },
    setDifficulty: (index, difficulty) => {
      void setDifficulty(index, difficulty);
    },
  };

  return (
    <LandingWorksheetContext.Provider value={value}>{children}</LandingWorksheetContext.Provider>
  );
}

export function LandingSheet() {
  const {
    entry,
    questions,
    slots,
    rngSeed,
    busy,
    error,
    status,
    typeNames,
    generatorHref,
    newWorksheet,
    newQuestions,
    setDifficulty,
  } = useLandingWorksheet();
  const ramp = entry ? galleryEntryRamp(entry) : null;

  return (
    <section
      className="landing-sheet"
      data-preset-id={entry?.id ?? ""}
      data-demo-difficulties={slots.map((slot) => slot.difficulty).join(",")}
      data-demo-seed={rngSeed != null ? String(rngSeed) : ""}
      data-demo-busy={busy ? "1" : "0"}
      aria-busy={busy}
    >
      <header className="worksheet-header">
        <h2>{entry?.title ?? "Worksheet"}</h2>
        <p className="worksheet-meta">
          <span>Name: ________________________</span>
          <span>Date: ______________</span>
        </p>
      </header>
      <div className="landing-sheet-top">
        <p className="landing-sheet-note" aria-live="polite">
          {status}
        </p>
        {ramp ? (
          <span className={`gallery-badge gallery-badge--${ramp.schedule}`}>
            {ramp.label}
            <span className="gallery-badge-range">
              D {ramp.d_min}–{ramp.d_max}
            </span>
          </span>
        ) : null}
      </div>

      {error ? <p className="error">{error}</p> : null}

      <ol className={busy && questions.length > 0 ? "question-list landing-questions is-loading" : "question-list landing-questions"}>
        {questions.map((question, index) => {
          const slot = slots[index];
          const difficulty = sentDifficulty(question);
          const prompt = collapseRedundantLeftGroups(question.prompt_latex || question.prompt_text);
          const topicName = typeNames[question.topic];
          const choices = slot ? difficultyChoices(slot.difficulty) : DIFFICULTY_OPTIONS;
          return (
            <li
              key={question.id || index}
              className="landing-question"
              data-latex={prompt}
              data-answer={question.answer_latex || ""}
              data-diagram={diagramKey(question.metadata)}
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
                      aria-label={`Difficulty for question ${index + 1}`}
                      value={difficultyValue(slot.difficulty)}
                      disabled={busy}
                      onChange={(event) => {
                        setDifficulty(index, clampDemoDifficulty(Number(event.target.value)));
                      }}
                    >
                      {choices.map((option) => (
                        <option key={difficultyValue(option)} value={difficultyValue(option)}>
                          {difficultyValue(option)}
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
        <button type="button" onClick={newWorksheet} disabled={busy}>
          New worksheet
        </button>
        <button type="button" onClick={newQuestions} disabled={busy || !entry}>
          New questions
        </button>
      </div>

      {generatorHref ? (
        <p className="landing-sheet-link">
          <Link href={generatorHref}>Open in the generator</Link>
        </p>
      ) : null}
    </section>
  );
}

export function LandingPresetList() {
  const { entries, entry, busy, loadEntry } = useLandingWorksheet();

  return (
    <section className="landing-section" aria-labelledby="landing-presets-heading">
      <h2 id="landing-presets-heading">Worksheet presets</h2>
      <p>Saved worksheets. View shows that worksheet in the preview.</p>
      <div className="landing-table-wrap">
        <table className="landing-table">
          <caption>{entries.length} saved worksheets</caption>
          <thead>
            <tr>
              <th scope="col">Worksheet</th>
              <th scope="col">Course</th>
              <th scope="col">Lesson</th>
              <th scope="col">Open</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((item) => {
              const selected = item.id === entry?.id;
              return (
                <tr
                  key={item.id}
                  data-preset-id={item.id}
                  className={selected ? "landing-preset-row is-active" : "landing-preset-row"}
                >
                  <td>{item.title}</td>
                  <td>{item.course}</td>
                  <td>{item.lesson}</td>
                  <td>
                    <button
                      type="button"
                      className="landing-preset-view"
                      aria-pressed={selected}
                      disabled={busy || selected}
                      onClick={() => loadEntry(item.id)}
                    >
                      {selected ? "Showing" : "View"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
