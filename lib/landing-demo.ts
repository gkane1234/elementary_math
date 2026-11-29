/**
 * Landing-hero worksheet.
 *
 * A sheet is five distinct types from `config/landing-demo-types.json`,
 * one question each. The first sheet runs easy to hard: question i uses
 * landing band i's `d_min` (D 0, 5, 10, 15, 20). Each control sends that
 * question's difficulty on its own section. Related topics stay off.
 *
 * The pool is Grade 6 `verified_ramp` topics plus the pre-algebra first
 * tranche. `question_engine/tests/test_landing_demo_pool.py` checks the
 * five-type sheet and that those band anchors change each type's question.
 */

import pool from "@/config/landing-demo-types.json";
import { freshGalleryRngSeed } from "@/lib/worksheet-gallery";
import type { TopicSection } from "@/lib/types";

export type DemoType = {
  id: string;
  name: string;
};

export type DemoBand = {
  d_min: number;
  d_max: number;
};

export type DemoSlot = {
  type: DemoType;
  /** Difficulty sent for this question. */
  difficulty: number;
};

export type DemoGeneratorSlot = {
  typeId: string;
  difficulty: number;
};

export type DemoGeneratorLink = {
  title: string;
  rngSeed: number | null;
  slots: DemoGeneratorSlot[];
};

const SCHEDULES = ["intro", "gentle", "moderate", "steep", "intense"] as const;

/** Same stride the generator uses for worksheet item k: seed + k * 1009. */
const SLOT_SEED_STRIDE = 1009;

export const DEMO_WORKSHEET_TITLE = "Practice worksheet";
export const DEMO_DIFFICULTY_MIN = 0;
export const DEMO_DIFFICULTY_MAX = 25;
export const DEMO_QUESTION_COUNT = pool.count;
export const DEMO_BANDS: DemoBand[] = pool.bands;
export const DEMO_START_BAND = pool.start_band;
export const DEMO_TYPES: DemoType[] = pool.types;

type SearchParamsLike = {
  get(name: string): string | null;
};

export function demoBand(index: number): DemoBand {
  const band = DEMO_BANDS[index];
  if (!band) {
    throw new Error(`Demo band ${index} is outside 0–${DEMO_BANDS.length - 1}`);
  }
  return band;
}

export function demoBandLabel(band: DemoBand): string {
  return `D ${band.d_min}\u2013${band.d_max}`;
}

export function demoBandSchedule(index: number): (typeof SCHEDULES)[number] {
  return SCHEDULES[index] ?? "gentle";
}

/** Initial difficulty for question `index`: that landing band's low end. */
export function defaultDemoDifficulty(index: number): number {
  const band = DEMO_BANDS[index];
  if (band) return band.d_min;
  const last = DEMO_BANDS[DEMO_BANDS.length - 1];
  return last ? last.d_max : DEMO_DIFFICULTY_MIN;
}

export function defaultDemoDifficulties(): number[] {
  return Array.from({ length: DEMO_QUESTION_COUNT }, (_, index) => defaultDemoDifficulty(index));
}

export function clampDemoDifficulty(value: number): number {
  if (!Number.isFinite(value)) return DEMO_DIFFICULTY_MIN;
  return Math.min(DEMO_DIFFICULTY_MAX, Math.max(DEMO_DIFFICULTY_MIN, value));
}

/** Badge color from the middle difficulty on the sheet. */
export function demoSheetSchedule(difficulties: readonly number[]): (typeof SCHEDULES)[number] {
  if (difficulties.length === 0) return "gentle";
  const sorted = [...difficulties].sort((left, right) => left - right);
  const mid = sorted[Math.floor((sorted.length - 1) / 2)] ?? DEMO_DIFFICULTY_MIN;
  const index = DEMO_BANDS.findIndex((band, bandIndex) => {
    const last = bandIndex === DEMO_BANDS.length - 1;
    return mid >= band.d_min && (last ? mid <= band.d_max : mid < band.d_max);
  });
  return demoBandSchedule(index < 0 ? 0 : index);
}

function shuffle<T>(items: readonly T[]): T[] {
  const copy = [...items];
  for (let index = copy.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(Math.random() * (index + 1));
    const current = copy[index];
    copy[index] = copy[swapIndex];
    copy[swapIndex] = current;
  }
  return copy;
}

/** Five distinct pool types, easy to hard. `exceptIds` are left out when the pool still has five others. */
export function pickDemoSheet(exceptIds: readonly string[] = []): DemoSlot[] {
  const count = DEMO_QUESTION_COUNT;
  const blocked = new Set(exceptIds);
  let source = DEMO_TYPES.filter((type) => !blocked.has(type.id));
  if (source.length < count) source = [...DEMO_TYPES];
  const picked: DemoType[] = [];
  const seen = new Set<string>();
  for (const type of shuffle(source)) {
    if (seen.has(type.id)) continue;
    seen.add(type.id);
    picked.push(type);
    if (picked.length === count) break;
  }
  if (picked.length < count) {
    throw new Error(`Landing pool has ${picked.length} types; need ${count}`);
  }
  return picked.map((type, index) => ({
    type,
    difficulty: defaultDemoDifficulty(index),
  }));
}

export function freshDemoRngSeed(): number {
  return freshGalleryRngSeed();
}

/**
 * Seed for question `index`.
 * The editor generates each section by itself, so the landing request cannot
 * leave one shared seed for the server to mix. Slot 0 keeps the worksheet
 * seed. Later slots use the same stride as `assign_slot_seeds`.
 */
export function demoSlotSeed(rngSeed: number, index: number): number {
  return rngSeed + index * SLOT_SEED_STRIDE;
}

/** POST /api/generate body: five sections, count 1, one difficulty each. No progressive expander. */
export function demoSectionsRequest(slots: readonly DemoSlot[], rngSeed: number) {
  return {
    title: DEMO_WORKSHEET_TITLE,
    worksheet_settings: {} as Record<string, unknown>,
    sections: slots.map((slot, index) => ({
      type_id: slot.type.id,
      count: 1,
      settings: {
        difficulty: slot.difficulty,
        count: 1,
        seed: demoSlotSeed(rngSeed, index),
      },
    })),
  };
}

/**
 * Generator link for this sheet.
 * Five type ids and difficulties fit in the query string, so the editor
 * reads them from the URL. `mode=manual` opens those sections directly.
 */
export function demoGeneratorHref(slots: readonly DemoSlot[], rngSeed: number): string {
  const params = new URLSearchParams({
    mode: "manual",
    types: slots.map((slot) => slot.type.id).join(","),
    difficulties: slots.map((slot) => String(slot.difficulty)).join(","),
    title: DEMO_WORKSHEET_TITLE,
    rng_seed: String(rngSeed),
  });
  return `/generate?${params.toString()}`;
}

function splitCsv(value: string | null): string[] {
  if (!value) return [];
  return value
    .split(",")
    .map((part) => part.trim())
    .filter((part) => part.length > 0);
}

function parseDifficultyToken(raw: string): number | null {
  if (!/^\d+(\.\d+)?$/.test(raw)) return null;
  const value = Number(raw);
  if (!Number.isFinite(value)) return null;
  return clampDemoDifficulty(value);
}

/** Read a landing `mode=manual` link. Returns null for any other generator URL. */
export function parseDemoGeneratorSearch(params: SearchParamsLike): DemoGeneratorLink | null {
  if (params.get("mode") !== "manual") return null;
  const typeIds = splitCsv(params.get("types"));
  const difficultyTokens = splitCsv(params.get("difficulties"));
  if (typeIds.length === 0 || typeIds.length !== difficultyTokens.length) return null;
  if (new Set(typeIds).size !== typeIds.length) return null;
  const slots: DemoGeneratorSlot[] = [];
  for (let index = 0; index < typeIds.length; index += 1) {
    const typeId = typeIds[index];
    if (!/^[A-Za-z0-9_]+$/.test(typeId)) return null;
    const difficulty = parseDifficultyToken(difficultyTokens[index]);
    if (difficulty == null) return null;
    slots.push({ typeId, difficulty });
  }
  const rngRaw = params.get("rng_seed");
  let rngSeed: number | null = null;
  if (rngRaw != null && rngRaw.trim() !== "") {
    const parsed = Number(rngRaw);
    if (!Number.isFinite(parsed)) return null;
    rngSeed = parsed;
  }
  const title = params.get("title")?.trim() || DEMO_WORKSHEET_TITLE;
  return { title, rngSeed, slots };
}

/** Manual topic rows for the worksheet editor. One question, difficulty stored on the section. */
export function demoSlotsToSections(
  slots: readonly DemoGeneratorSlot[],
  rngSeed: number | null,
): TopicSection[] {
  return slots.map((slot, index) => ({
    id: `landing-${index + 1}-${slot.typeId}`,
    type_id: slot.typeId,
    count: 1,
    settings: {
      difficulty: slot.difficulty,
      count: 1,
      ...(rngSeed != null ? { seed: demoSlotSeed(rngSeed, index) } : {}),
    },
  }));
}
