"use client";

import Link from "next/link";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { InteractiveWorksheet } from "@/components/InteractiveWorksheet";
import { WorksheetPageLayout } from "@/components/WorksheetPageLayout";
import {
  generateFromSections,
  generateProgressive,
  type ProgressiveGenerateResult,
  type SectionGenerateResult,
} from "@/lib/api";
import { resolveColumnCount } from "@/lib/columns";
import { collapseRedundantLeftGroups } from "@/lib/latex";
import { formatDifficulty } from "@/lib/landing";
import {
  OPEN_WORKSHEET_IN_EDITOR_LABEL,
  canShiftSheetDifficulties,
  clampDemoDifficulty,
  demoGeneratorHref,
  demoSectionsRequest,
  freshDemoRngSeed,
  pickDifferentGalleryEntry,
  shiftSheetDifficulties,
  slotsFromGeneratedSections,
  type SheetSlot,
} from "@/lib/landing-demo";
import { formatTopicLabel } from "@/lib/topic-labels";
import type { Question, QuestionTypeInfo, WorksheetDraft } from "@/lib/types";
import { questionSetToDraft } from "@/lib/worksheet";
import type { PageLayoutSettings } from "@/lib/worksheet-page-layout";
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
  shiftDifficulties: (direction: -1 | 1) => void;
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

const LANDING_PAGE_LAYOUT: PageLayoutSettings = {
  showPageBreaks: false,
  targetPages: "auto",
};

const NO_QUESTION_TYPES: QuestionTypeInfo[] = [];

function ignoreWorksheetEdit(_worksheet: WorksheetDraft) {}

function sentDifficulty(question: Question): number | null {
  const settings = question.metadata?.generation_settings;
  if (settings && typeof settings === "object" && "difficulty" in settings) {
    const value = (settings as { difficulty?: unknown }).difficulty;
    if (typeof value === "number" && Number.isFinite(value)) return value;
  }
  return null;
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
  const busyRef = useRef(false);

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
      busyRef.current = true;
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
        if (id === requestId.current) {
          busyRef.current = false;
          setBusy(false);
        }
      }
    },
    [apply],
  );

  const applySlots = useCallback(
    async (nextSlots: SheetSlot[], message: string, failure: string) => {
      const currentEntry = entryRef.current;
      const currentSeed = rngRef.current;
      if (!currentEntry || busyRef.current) return;
      const previousSlots = slotsRef.current;
      const previousQuestions = questionsRef.current;
      const id = ++requestId.current;
      busyRef.current = true;
      slotsRef.current = nextSlots;
      setSlots(nextSlots);
      setStatus(message);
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
        setStatus(failure);
      } finally {
        if (id === requestId.current) {
          busyRef.current = false;
          setBusy(false);
        }
      }
    },
    [apply],
  );

  const setDifficulty = useCallback(
    async (index: number, difficulty: number) => {
      const currentSlots = slotsRef.current;
      const slot = currentSlots[index];
      if (!entryRef.current || !slot || busyRef.current) return;
      if (Math.abs(slot.difficulty - difficulty) < 1e-4) return;
      const nextSlots = currentSlots.map((item, slotIndex) =>
        slotIndex === index ? { ...item, difficulty } : item,
      );
      await applySlots(
        nextSlots,
        `Updating question ${index + 1} to D ${formatDifficulty(difficulty)}…`,
        "Could not update that difficulty.",
      );
    },
    [applySlots],
  );

  const shiftDifficulties = useCallback(
    async (direction: -1 | 1) => {
      const currentSlots = slotsRef.current;
      if (!entryRef.current || busyRef.current) return;
      if (!canShiftSheetDifficulties(currentSlots, direction)) return;
      const nextSlots = shiftSheetDifficulties(currentSlots, direction);
      await applySlots(
        nextSlots,
        direction < 0 ? "Making an easier sheet…" : "Making a harder sheet…",
        direction < 0 ? "Could not make an easier sheet." : "Could not make a harder sheet.",
      );
    },
    [applySlots],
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
    !busy &&
    entry &&
    rngSeed != null &&
    slots.length > 0 &&
    questions.length === slots.length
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
    shiftDifficulties: (direction) => {
      void shiftDifficulties(direction);
    },
    setDifficulty: (index, difficulty) => {
      void setDifficulty(index, difficulty);
    },
  };

  return (
    <LandingWorksheetContext.Provider value={value}>{children}</LandingWorksheetContext.Provider>
  );
}

function LandingWorksheetPage({
  contentKey,
  busy,
  children,
}: {
  contentKey: string;
  busy: boolean;
  children: ReactNode;
}) {
  const frameRef = useRef<HTMLDivElement>(null);
  const pageRef = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<{ scale: number; height: number } | null>(null);

  useLayoutEffect(() => {
    const frame = frameRef.current;
    const page = pageRef.current;
    if (!frame || !page) return;

    const measure = () => {
      const styles = window.getComputedStyle(frame);
      const padX = (parseFloat(styles.paddingLeft) || 0) + (parseFloat(styles.paddingRight) || 0);
      const frameWidth = frame.clientWidth - padX;
      const pageWidth = page.offsetWidth;
      const pageHeight = page.offsetHeight;
      if (frameWidth <= 0 || pageWidth <= 0 || pageHeight <= 0) return;
      const scale = Math.min(1, frameWidth / pageWidth);
      const height = Math.ceil(pageHeight * scale);
      setBox((current) => {
        if (current && Math.abs(current.scale - scale) < 0.002 && current.height === height) {
          return current;
        }
        return { scale, height };
      });
    };

    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(frame);
    observer.observe(page);
    const timers = [350, 1000, 2000].map((delay) => window.setTimeout(measure, delay));
    return () => {
      observer.disconnect();
      for (const timer of timers) window.clearTimeout(timer);
    };
  }, [contentKey]);

  return (
    <div
      ref={frameRef}
      className={busy ? "landing-page-frame is-loading" : "landing-page-frame"}
      data-preview="worksheet-page"
    >
      <div className="landing-page-sizer" style={box ? { height: box.height } : undefined}>
        <div
          ref={pageRef}
          className="landing-page-scale"
          style={{
            transform: `scale(${box?.scale ?? 1})`,
            visibility: box ? "visible" : "hidden",
          }}
        >
          {children}
        </div>
      </div>
    </div>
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
    shiftDifficulties,
    setDifficulty,
  } = useLandingWorksheet();
  const ramp = entry ? galleryEntryRamp(entry) : null;
  const liveRange = (() => {
    if (slots.length === 0) {
      return ramp ? `D ${ramp.d_min}\u2013${ramp.d_max}` : "";
    }
    const values = slots.map((slot) => slot.difficulty);
    const min = Math.min(...values);
    const max = Math.max(...values);
    if (Math.abs(min - max) < 1e-6) return `D ${formatDifficulty(min)}`;
    return `D ${formatDifficulty(min)}\u2013${formatDifficulty(max)}`;
  })();
  const canEasier = canShiftSheetDifficulties(slots, -1);
  const canHarder = canShiftSheetDifficulties(slots, 1);
  const columnCount = resolveColumnCount(questions.length, "auto");
  const worksheet = useMemo(
    () =>
      questionSetToDraft({
        title: entry?.title ?? "Worksheet",
        questions,
        columns: columnCount,
      }),
    [columnCount, entry?.title, questions],
  );
  const pageKey = useMemo(
    () =>
      [
        entry?.id ?? "",
        worksheet.title,
        String(columnCount),
        ...questions.map((question) => `${question.id}:${question.prompt_latex}`),
      ].join("|"),
    [columnCount, entry?.id, questions, worksheet.title],
  );

  return (
    <section
      className="landing-sheet"
      data-preset-id={entry?.id ?? ""}
      data-demo-title={entry?.title ?? ""}
      data-demo-difficulties={slots.map((slot) => slot.difficulty).join(",")}
      data-demo-seed={rngSeed != null ? String(rngSeed) : ""}
      data-demo-columns={String(columnCount)}
      data-demo-busy={busy ? "1" : "0"}
      aria-busy={busy}
    >
      <div className="landing-sheet-top">
        <p className="landing-sheet-note" aria-live="polite">
          {status}
        </p>
        {ramp ? (
          <span className={`gallery-badge gallery-badge--${ramp.schedule}`}>
            {ramp.label}
            <span className="gallery-badge-range">{liveRange}</span>
          </span>
        ) : null}
      </div>

      {error ? <p className="error">{error}</p> : null}

      <LandingWorksheetPage contentKey={pageKey} busy={busy && questions.length > 0}>
        <WorksheetPageLayout settings={LANDING_PAGE_LAYOUT} contentKey={pageKey}>
          <InteractiveWorksheet
            variant="page"
            worksheet={worksheet}
            types={NO_QUESTION_TYPES}
            pageTitle={entry?.title ?? "Worksheet"}
            loading={busy && questions.length === 0}
            emptyLabel={error ? "This sheet could not be generated." : "Opening a worksheet…"}
            onChange={ignoreWorksheetEdit}
            difficultyBusy={busy}
            onQuestionDifficulty={(questionId, difficulty) => {
              const index = questions.findIndex((question) => question.id === questionId);
              if (index < 0) return;
              void setDifficulty(index, clampDemoDifficulty(difficulty));
            }}
          />
        </WorksheetPageLayout>
      </LandingWorksheetPage>

      {questions.length > 0 ? (
        <div className="landing-difficulty-editor">
          <h3>Question difficulty</h3>
          <ol>
            {questions.map((question, index) => {
              const slot = slots[index];
              const difficulty = sentDifficulty(question);
              const prompt = collapseRedundantLeftGroups(question.prompt_latex || question.prompt_text);
              const topicName = typeNames[question.topic];
              return (
                <li
                  key={question.id || index}
                  data-latex={prompt}
                  data-answer={question.answer_latex || ""}
                  data-diagram={diagramKey(question.metadata)}
                  data-question-topic={question.topic}
                  data-generated-difficulty={difficulty ?? ""}
                >
                  <span>
                    {index + 1}. {formatTopicLabel(question.topic, topicName)}
                  </span>
                  {slot ? (
                    <span className="landing-difficulty">
                      D {formatDifficulty(slot.difficulty)}
                    </span>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </div>
      ) : null}

      <div className="landing-demo-controls">
        <button type="button" onClick={newWorksheet} disabled={busy}>
          New worksheet
        </button>
        <button type="button" onClick={newQuestions} disabled={busy || !entry}>
          New questions
        </button>
        <button
          type="button"
          onClick={() => shiftDifficulties(-1)}
          disabled={busy || !canEasier}
        >
          Easier
        </button>
        <button
          type="button"
          onClick={() => shiftDifficulties(1)}
          disabled={busy || !canHarder}
        >
          Harder
        </button>
        {generatorHref ? (
          <Link className="landing-open-editor" href={generatorHref}>
            {OPEN_WORKSHEET_IN_EDITOR_LABEL}
          </Link>
        ) : (
          <button type="button" className="landing-open-editor" disabled>
            {OPEN_WORKSHEET_IN_EDITOR_LABEL}
          </button>
        )}
      </div>
    </section>
  );
}

export function LandingPresetList() {
  const { entries, entry, busy, loadEntry, questions } = useLandingWorksheet();
  const followExamples = useRef(false);

  useEffect(() => {
    const examples = () => document.getElementById("question-examples");
    const align = () => {
      if (!followExamples.current) return;
      if (window.location.hash !== "#question-examples") return;
      examples()?.scrollIntoView({ block: "start" });
    };
    const onHash = () => {
      followExamples.current = window.location.hash === "#question-examples";
      align();
    };
    const disarm = () => {
      followExamples.current = false;
    };
    followExamples.current = window.location.hash === "#question-examples";
    align();
    window.addEventListener("hashchange", onHash);
    window.addEventListener("wheel", disarm, { passive: true });
    window.addEventListener("touchmove", disarm, { passive: true });
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("wheel", disarm);
      window.removeEventListener("touchmove", disarm);
    };
  }, []);

  useEffect(() => {
    if (!followExamples.current) return;
    if (window.location.hash !== "#question-examples") return;
    const target = document.getElementById("question-examples");
    target?.scrollIntoView({ block: "start" });
    const hero = document.querySelector(".landing-hero");
    if (!hero || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      if (!followExamples.current) return;
      if (window.location.hash !== "#question-examples") return;
      target?.scrollIntoView({ block: "start" });
    });
    observer.observe(hero);
    return () => observer.disconnect();
  }, [busy, questions.length]);

  return (
    <section
      id="question-examples"
      className="landing-section"
      aria-labelledby="landing-presets-heading"
    >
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
