/**
 * Letter-page fit helpers for worksheet preview/print.
 *
 * Content height is measured on the print layout; scales map to CSS variables
 * (--ws-space-scale, --ws-font-scale, --ws-gap-scale, --ws-margin-scale,
 * --ws-question-scale).
 *
 * Question size is a separate scale. Narrow questions share a row when their
 * scaled width fits the letter content box. Long prompts and diagrams stay
 * on their own line.
 */

import { hasRenderableDiagram } from "./diagram-metadata";
import { extractGraphMetadata } from "./graph-metadata";
import { getMultipleChoiceChoices } from "./multiple-choice";

export type TargetPages = "auto" | 1 | 2 | 3 | 4 | 5 | 6;

export type PageLayoutSettings = {
  showPageBreaks: boolean;
  targetPages: TargetPages;
  /**
   * 1 keeps today's type size. Smaller values shrink question content so
   * more questions can share a row. Omitted means 1.
   */
  questionScale?: number;
};

export type FitStatus = "auto" | "tight" | "spread" | "overflow";

export type FitScales = {
  spaceScale: number;
  fontScale: number;
  gapScale: number;
  marginScale: number;
  status: FitStatus;
  estimatedPages: number;
  targetPages: TargetPages;
};

/** Letter at 96dpi. Matches `@page { size: letter; margin: 0.5in }` in globals.css. */
export const LETTER_DPI = 96;
export const LETTER_PAGE_HEIGHT_PX = 11 * LETTER_DPI;
export const LETTER_MARGIN_IN = 0.5;
export const LETTER_MARGIN_PX = LETTER_MARGIN_IN * LETTER_DPI;
export const PAGE_CONTENT_HEIGHT_PX = LETTER_PAGE_HEIGHT_PX - 2 * LETTER_MARGIN_PX;

export const MIN_SPACE_SCALE = 0.35;
export const MAX_SPACE_SCALE = 3;
export const MIN_FONT_SCALE = 0.78;
export const MAX_FONT_SCALE = 1;
export const MIN_GAP_SCALE = 0.4;
export const MAX_GAP_SCALE = 2.25;
export const MIN_MARGIN_SCALE = 0.55;
export const MAX_MARGIN_SCALE = 1;

/** Letter content width: 8.5in minus 0.5in margins, at 96dpi. */
export const PAGE_CONTENT_WIDTH_PX = (8.5 - 2 * LETTER_MARGIN_IN) * LETTER_DPI;

/** Matches `.question-columns` gap (`2rem`) at the default root font size. */
export const QUESTION_ROW_GAP_PX = 32;
export const MAX_QUESTIONS_PER_ROW = 3;
export const MIN_QUESTION_SCALE = 0.72;
export const MAX_QUESTION_SCALE = 1;
/** Number label plus the prompt's own padding, before the text width. */
export const QUESTION_CHROME_PX = 42;
export const QUESTION_PX_PER_CHAR = 8.4;
export const MIN_QUESTION_WIDTH_PX = 150;

export const QUESTION_SCALE_OPTIONS: Array<{ value: number; label: string }> = [
  { value: 1, label: "Default" },
  { value: 0.85, label: "Smaller" },
  { value: MIN_QUESTION_SCALE, label: "Small" },
];

export const DEFAULT_PAGE_LAYOUT: PageLayoutSettings = {
  showPageBreaks: true,
  targetPages: "auto",
  questionScale: 1,
};

export const TARGET_PAGE_OPTIONS: Array<{ value: TargetPages; label: string }> = [
  { value: "auto", label: "Auto" },
  { value: 1, label: "1 page" },
  { value: 2, label: "2 pages" },
  { value: 3, label: "3 pages" },
  { value: 4, label: "4 pages" },
  { value: 5, label: "5 pages" },
  { value: 6, label: "6 pages" },
];

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function parseTargetPages(raw: string): TargetPages {
  if (raw === "auto") return "auto";
  const n = Number(raw);
  if (n === 1 || n === 2 || n === 3 || n === 4 || n === 5 || n === 6) return n;
  return "auto";
}

export function estimatePageCount(contentHeightPx: number): number {
  if (contentHeightPx <= 0) return 1;
  return Math.max(1, Math.ceil(contentHeightPx / PAGE_CONTENT_HEIGHT_PX - 1e-6));
}

/**
 * Derive layout scales from natural (unscaled) content height vs target pages.
 * Whitespace scales first; font/margins only when tightening.
 */
export function computeFitScales(
  naturalContentHeightPx: number,
  targetPages: TargetPages,
): FitScales {
  const estimatedPages = estimatePageCount(naturalContentHeightPx);

  if (targetPages === "auto" || naturalContentHeightPx <= 0) {
    return {
      spaceScale: 1,
      fontScale: 1,
      gapScale: 1,
      marginScale: 1,
      status: "auto",
      estimatedPages,
      targetPages,
    };
  }

  const targetHeight = targetPages * PAGE_CONTENT_HEIGHT_PX;
  const ratio = targetHeight / naturalContentHeightPx;

  if (ratio >= 0.98 && ratio <= 1.02) {
    return {
      spaceScale: 1,
      fontScale: 1,
      gapScale: 1,
      marginScale: 1,
      status: "auto",
      estimatedPages: targetPages,
      targetPages,
    };
  }

  if (ratio > 1) {
    // Content short: spread spacing/gaps so material fills toward N pages.
    const spaceScale = clamp(ratio, 1, MAX_SPACE_SCALE);
    const leftover = ratio / spaceScale;
    const gapScale = clamp(leftover, 1, MAX_GAP_SCALE);
    return {
      spaceScale,
      fontScale: 1,
      gapScale,
      marginScale: 1,
      status: "spread",
      estimatedPages: targetPages,
      targetPages,
    };
  }

  // Content tall: tighten spacing, then gaps, then font, then margins.
  let remaining = ratio;
  const spaceScale = clamp(remaining, MIN_SPACE_SCALE, 1);
  remaining = remaining / spaceScale;

  const gapScale = clamp(remaining, MIN_GAP_SCALE, 1);
  remaining = remaining / gapScale;

  const fontScale = clamp(remaining, MIN_FONT_SCALE, 1);
  remaining = remaining / fontScale;

  const marginScale = clamp(remaining, MIN_MARGIN_SCALE, 1);
  remaining = remaining / marginScale;

  const status: FitStatus = remaining < 0.97 ? "overflow" : "tight";

  return {
    spaceScale,
    fontScale,
    gapScale,
    marginScale,
    status,
    estimatedPages: status === "overflow" ? estimatedPages : targetPages,
    targetPages,
  };
}

export function fitScalesToCssVars(
  scales: FitScales,
  questionScale?: number,
): Record<string, string> {
  return {
    "--ws-space-scale": String(scales.spaceScale),
    "--ws-font-scale": String(scales.fontScale),
    "--ws-gap-scale": String(scales.gapScale),
    "--ws-margin-scale": String(scales.marginScale),
    "--ws-question-scale": String(parseQuestionScale(questionScale)),
    "--ws-page-content-height": `${PAGE_CONTENT_HEIGHT_PX}px`,
    "--ws-page-margin": `calc(${LETTER_MARGIN_IN}in * var(--ws-margin-scale))`,
  };
}

export function parseQuestionScale(raw: string | number | null | undefined): number {
  if (raw == null || raw === "") return 1;
  const n = typeof raw === "number" ? raw : Number(raw);
  if (!Number.isFinite(n)) return 1;
  const rounded = Math.round(n * 100) / 100;
  return clamp(rounded, MIN_QUESTION_SCALE, MAX_QUESTION_SCALE);
}

/** Half a letter row, after the gap between two questions. */
export function questionHalfRowPx(
  pageWidthPx: number = PAGE_CONTENT_WIDTH_PX,
  gapPx: number = QUESTION_ROW_GAP_PX,
): number {
  return (pageWidthPx - gapPx) / 2;
}

/**
 * Approximate the unscaled width of a prompt. Math runs count as their
 * source body; `\text{...}` counts as the words inside.
 */
export function promptVisibleLength(source: string | null | undefined): number {
  if (!source) return 0;
  let text = source.trim();
  const mathWidths: number[] = [];
  text = text.replace(/\$\$([\s\S]*?)\$\$|\$([^$]+)\$/g, (_match, display: string | undefined, inline: string | undefined) => {
    const body = String(display ?? inline ?? "");
    const stripped = body.replace(/\\[a-zA-Z]+/g, "").replace(/[{}]/g, "").replace(/\s+/g, "");
    mathWidths.push(Math.max(1, Math.round(stripped.length * 0.9)));
    return "\u0000";
  });
  text = text.replace(/\\(?:text|mathrm|mathbf|textit|operatorname)\{([^}]*)\}/g, "$1");
  text = text.replace(/\\[a-zA-Z]+/g, "");
  text = text.replace(/[{}\\]/g, "");
  text = text.replace(/\s+/g, " ").trim();
  let count = 0;
  let mathIndex = 0;
  for (const char of text) {
    if (char === "\u0000") {
      count += mathWidths[mathIndex] ?? 1;
      mathIndex += 1;
      continue;
    }
    count += 1;
  }
  return count;
}

export function widthFromVisibleChars(chars: number): number {
  return Math.max(
    MIN_QUESTION_WIDTH_PX,
    Math.round(QUESTION_CHROME_PX + Math.max(0, chars) * QUESTION_PX_PER_CHAR),
  );
}

export type QuestionPackSource = {
  id: string;
  prompt_latex?: string | null;
  prompt_text?: string | null;
  metadata?: Record<string, unknown> | null;
};

export type QuestionPackMetrics = {
  widthPx: number;
  /** Diagram or graph that needs the whole line at every size. */
  fullRow: boolean;
};

export function questionPackMetrics(question: {
  prompt_latex?: string | null;
  prompt_text?: string | null;
  metadata?: Record<string, unknown> | null;
}): QuestionPackMetrics {
  const metadata = question.metadata ?? undefined;
  const graph = extractGraphMetadata(metadata);
  const hasGraph = Boolean(graph?.number_line_spec || graph?.graph_spec);
  if (hasRenderableDiagram(metadata) || hasGraph) {
    return { widthPx: PAGE_CONTENT_WIDTH_PX, fullRow: true };
  }

  let chars = promptVisibleLength(question.prompt_latex || question.prompt_text || "");
  const choices = getMultipleChoiceChoices(metadata);
  if (choices) {
    for (const choice of choices) {
      chars = Math.max(chars, promptVisibleLength(choice.latex) + 2);
    }
  }
  return { widthPx: widthFromVisibleChars(chars), fullRow: false };
}

export type PackableQuestion = {
  id: string;
  /** Preferred width at question scale 1, in CSS pixels. */
  widthPx: number;
  fullRow?: boolean;
};

export type PackQuestionRowsOptions = {
  pageWidthPx?: number;
  questionScale?: number;
  /** Existing column setting. Shrinking, or a 1-column sheet, may pack up to 3. */
  columnCount?: number;
  gapPx?: number;
};

function rowCapacity(columnCount: number, questionScale: number): number {
  const columns = clamp(Math.round(columnCount) || 1, 1, MAX_QUESTIONS_PER_ROW);
  if (questionScale < 0.999 || columns <= 1) return MAX_QUESTIONS_PER_ROW;
  return columns;
}

/** A question can sit beside another when it takes at most half the row. */
export function questionCanShareRow(
  widthPx: number,
  questionScale: number,
  pageWidthPx: number = PAGE_CONTENT_WIDTH_PX,
  gapPx: number = QUESTION_ROW_GAP_PX,
): boolean {
  return widthPx * questionScale <= questionHalfRowPx(pageWidthPx, gapPx) + 0.01;
}

/**
 * Greedy left-to-right rows. A narrow question shares the line. A wide
 * question, or a diagram/graph, keeps the line to itself.
 */
export function packQuestionRows<T extends PackableQuestion>(
  items: T[],
  options: PackQuestionRowsOptions = {},
): T[][] {
  const pageWidth = options.pageWidthPx ?? PAGE_CONTENT_WIDTH_PX;
  const scale = parseQuestionScale(options.questionScale ?? 1);
  const gap = options.gapPx ?? QUESTION_ROW_GAP_PX;
  const columns = options.columnCount ?? 1;
  const limit = rowCapacity(columns, scale);
  const rows: T[][] = [];
  let current: T[] = [];

  const flush = () => {
    if (current.length === 0) return;
    rows.push(current);
    current = [];
  };

  const scaledWidth = (item: T) => item.widthPx * scale;

  for (const item of items) {
    const shareable = !item.fullRow && questionCanShareRow(item.widthPx, scale, pageWidth, gap);
    if (!shareable) {
      flush();
      rows.push([item]);
      continue;
    }

    if (current.length === 0) {
      current = [item];
      continue;
    }

    const next = [...current, item];
    const used =
      next.reduce((sum, entry) => sum + scaledWidth(entry), 0) + gap * (next.length - 1);
    if (next.length <= limit && used <= pageWidth + 0.01) {
      current = next;
      continue;
    }
    flush();
    current = [item];
  }

  flush();
  return rows;
}

/** Pack worksheet questions, preserving object identity and order inside each row. */
export function packWorksheetQuestions<T extends QuestionPackSource>(
  questions: T[],
  options: PackQuestionRowsOptions = {},
): T[][] {
  const packed = packQuestionRows(
    questions.map((question) => {
      const metrics = questionPackMetrics(question);
      return { id: question.id, ...metrics, question };
    }),
    options,
  );
  return packed.map((row) => row.map((item) => item.question));
}
