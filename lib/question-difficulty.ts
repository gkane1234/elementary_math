/** Per-question difficulty on a worksheet (0–25), independent of the sheet-level ramp. */

export const QUESTION_DIFFICULTY_MIN = 0;
export const QUESTION_DIFFICULTY_MAX = 25;
export const QUESTION_DIFFICULTY_STEP = 1;
/** Badge − / + moves by this fraction of the current difficulty. */
export const QUESTION_DIFFICULTY_RELATIVE_STEP = 0.1;
/**
 * Smallest badge nudge. Ten percent of 0 is 0, so the bottom of the scale
 * still moves by half a point.
 */
export const QUESTION_DIFFICULTY_MIN_NUDGE = 0.5;

export type DifficultyDirection = "easier" | "harder";

const LEGACY_TIER_DIFFICULTY: Record<string, number> = {
  easy: 3,
  medium: 8,
  hard: 14,
};

function asFiniteNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

function legacyTier(value: unknown): number | null {
  if (typeof value !== "string") return null;
  return LEGACY_TIER_DIFFICULTY[value.trim().toLowerCase()] ?? null;
}

/** Round into 0–25. Non-finite values land on the floor. */
export function clampQuestionDifficulty(value: number): number {
  if (!Number.isFinite(value)) return QUESTION_DIFFICULTY_MIN;
  const clamped = Math.min(QUESTION_DIFFICULTY_MAX, Math.max(QUESTION_DIFFICULTY_MIN, value));
  return Math.round(clamped * 10000) / 10000;
}

/**
 * Move one step toward easier or harder.
 * The result stays inside 0–25. A step that would leave the range clamps.
 */
export function stepQuestionDifficulty(current: number, direction: DifficultyDirection): number {
  const base = clampQuestionDifficulty(current);
  const delta = direction === "easier" ? -QUESTION_DIFFICULTY_STEP : QUESTION_DIFFICULTY_STEP;
  return clampQuestionDifficulty(base + delta);
}

/** False when the question is already at the end of the 0–25 range. */
export function canStepQuestionDifficulty(current: number, direction: DifficultyDirection): boolean {
  const base = clampQuestionDifficulty(current);
  return stepQuestionDifficulty(base, direction) !== base;
}

/** How far a badge − / + click moves. Ten percent of the current value, at least 0.5. */
export function questionDifficultyNudge(current: number): number {
  const base = clampQuestionDifficulty(current);
  const raw = Math.max(base * QUESTION_DIFFICULTY_RELATIVE_STEP, QUESTION_DIFFICULTY_MIN_NUDGE);
  return Math.round(raw * 10) / 10;
}

/** Move by about 10%. The result stays inside 0–25. */
export function nudgeQuestionDifficulty(current: number, direction: DifficultyDirection): number {
  const base = clampQuestionDifficulty(current);
  const delta = questionDifficultyNudge(base);
  const next = direction === "easier" ? base - delta : base + delta;
  return clampQuestionDifficulty(next);
}

/** False when a 10% nudge would leave the difficulty unchanged. */
export function canNudgeQuestionDifficulty(current: number, direction: DifficultyDirection): boolean {
  const base = clampQuestionDifficulty(current);
  return nudgeQuestionDifficulty(base, direction) !== base;
}

/** Parse a typed difficulty. Empty or non-numeric text does not produce a value. */
export function parseQuestionDifficultyInput(value: string): number | null {
  const text = value.trim();
  if (text === "") return null;
  const parsed = Number(text);
  if (!Number.isFinite(parsed)) return null;
  return clampQuestionDifficulty(parsed);
}

/**
 * Difficulty the generator will actually use.
 * Matches `settings_difficulty`: conceptual axis, then numeric difficulty, then an EMH tier.
 */
export function readSettingsDifficulty(settings: Record<string, unknown> | null | undefined): number | null {
  if (!settings) return null;
  if ("conceptual_difficulty" in settings && settings.conceptual_difficulty != null) {
    const conceptual = asFiniteNumber(settings.conceptual_difficulty);
    if (conceptual != null) return conceptual;
  }
  if ("difficulty" in settings && settings.difficulty != null) {
    const numeric = asFiniteNumber(settings.difficulty);
    if (numeric != null) return numeric;
    const named = legacyTier(settings.difficulty);
    if (named != null) return named;
  }
  return legacyTier(settings.difficulty_tier);
}

export function readQuestionDifficulty(question: {
  generation_settings?: Record<string, unknown> | null;
  metadata?: Record<string, unknown> | null;
}): number | null {
  const direct = readSettingsDifficulty(question.generation_settings);
  if (direct != null) return direct;
  const nested = question.metadata?.generation_settings;
  if (nested && typeof nested === "object") {
    return readSettingsDifficulty(nested as Record<string, unknown>);
  }
  return null;
}

/**
 * Settings for one regenerate call at `difficulty`.
 * Writes the numeric difficulty the engine reads. Spec difficulty is left alone.
 */
export function withQuestionDifficulty(
  settings: Record<string, unknown>,
  difficulty: number,
): Record<string, unknown> {
  const next: Record<string, unknown> = {
    ...settings,
    difficulty,
  };
  if ("conceptual_difficulty" in settings && settings.conceptual_difficulty != null) {
    next.conceptual_difficulty = difficulty;
  }
  return next;
}

/** Same stride the worksheet uses between question slots. */
const DIFFICULTY_SEED_STRIDE = 1009;

/**
 * A new seed for the redraw. A one-point difficulty step often keeps the same
 * seeded problem, so easier/harder must not replay that seed.
 */
export function nextDifficultySeed(seed: unknown, difficulty: number): number {
  const current = typeof seed === "number" && Number.isFinite(seed) ? Math.trunc(Math.abs(seed)) : 0;
  const bump = DIFFICULTY_SEED_STRIDE + Math.round(clampQuestionDifficulty(difficulty));
  const next = (current + bump) % 2147483646;
  return next === 0 ? bump : next;
}

function reseedForDifficulty(
  settings: Record<string, unknown>,
  difficulty: number,
): Record<string, unknown> {
  const next = { ...settings };
  next.seed = nextDifficultySeed(settings.seed, difficulty);
  for (const key of Object.keys(settings)) {
    if (key !== "seed" && key.endsWith("_seed") && typeof settings[key] === "number") {
      next[key] = nextDifficultySeed(settings[key], difficulty);
    }
  }
  return next;
}

export type AdjustedQuestionDifficulty = {
  difficulty: number;
  settings: Record<string, unknown>;
};

/**
 * Next settings for Make easier / Make harder.
 * Returns null at the 0 or 25 end so the caller does not regenerate unchanged.
 */
export function adjustQuestionDifficulty(
  settings: Record<string, unknown>,
  direction: DifficultyDirection,
): AdjustedQuestionDifficulty | null {
  const current = readSettingsDifficulty(settings);
  const base = current == null ? QUESTION_DIFFICULTY_MIN : current;
  if (!canStepQuestionDifficulty(base, direction)) return null;
  const difficulty = stepQuestionDifficulty(base, direction);
  return {
    difficulty,
    settings: reseedForDifficulty(withQuestionDifficulty(settings, difficulty), difficulty),
  };
}

/**
 * Next settings for a badge edit: a typed value or a ±10% nudge.
 * Returns null when the clamped value matches the difficulty already stored.
 */
export function applyQuestionDifficulty(
  settings: Record<string, unknown>,
  difficulty: number,
): AdjustedQuestionDifficulty | null {
  if (!Number.isFinite(difficulty)) return null;
  const next = clampQuestionDifficulty(difficulty);
  const current = readSettingsDifficulty(settings);
  if (current != null && clampQuestionDifficulty(current) === next) return null;
  return {
    difficulty: next,
    settings: reseedForDifficulty(withQuestionDifficulty(settings, next), next),
  };
}

/** Badge label, trimmed to the generator's 4-decimal difficulty. */
export function formatQuestionDifficulty(value: number): string {
  const clamped = clampQuestionDifficulty(value);
  if (Number.isInteger(clamped)) return String(clamped);
  return String(clamped);
}

/**
 * Hue for the difficulty badge. Low D is a calm blue; high D is a warm red.
 * Mid values pass through green and amber so a glance separates the ends.
 */
export function difficultyHue(difficulty: number): number {
  const span = QUESTION_DIFFICULTY_MAX - QUESTION_DIFFICULTY_MIN;
  const t = (clampQuestionDifficulty(difficulty) - QUESTION_DIFFICULTY_MIN) / span;
  return Math.round(205 - t * 197);
}
