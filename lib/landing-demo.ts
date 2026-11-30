/**
 * Landing worksheet.
 *
 * The sheet is one saved gallery template (main catalog plus Geometry).
 * New worksheet picks a different template. Generation uses that entry's
 * progressive request: seeds, count, ramp, pairing, scope, topics, and style.
 *
 * After the sheet exists, each question's difficulty can change. Opening the
 * sheet in the editor carries that title, topic order, difficulties, and
 * seeds, including repeated topics from a ramp.
 */

/** Control that opens the worksheet currently shown in the landing preview. */
export const OPEN_WORKSHEET_IN_EDITOR_LABEL = "Open worksheet in generator/editor";

import type { GalleryEntry } from "@/lib/worksheet-gallery";
import { freshGalleryRngSeed } from "@/lib/worksheet-gallery";
import type { GenerateSection, TopicSection } from "@/lib/types";

export type SheetSlot = {
  typeId: string;
  difficulty: number;
  seed: number | null;
};

export type DemoGeneratorLink = {
  title: string;
  rngSeed: number | null;
  slots: SheetSlot[];
};

type SearchParamsLike = {
  get(name: string): string | null;
};

export const DEMO_DIFFICULTY_MIN = 0;
export const DEMO_DIFFICULTY_MAX = 25;

/** Same stride `assign_slot_seeds` uses when a link has one worksheet seed. */
const SLOT_SEED_STRIDE = 1009;

export function freshDemoRngSeed(): number {
  return freshGalleryRngSeed();
}

export function clampDemoDifficulty(value: number): number {
  if (!Number.isFinite(value)) return DEMO_DIFFICULTY_MIN;
  return Math.min(DEMO_DIFFICULTY_MAX, Math.max(DEMO_DIFFICULTY_MIN, value));
}

export function demoSlotSeed(rngSeed: number, index: number): number {
  return rngSeed + index * SLOT_SEED_STRIDE;
}

/** Another saved template. With one entry, that entry is returned. */
export function pickDifferentGalleryEntry(
  entries: readonly GalleryEntry[],
  currentId?: string,
  random: () => number = Math.random,
): GalleryEntry {
  if (entries.length === 0) {
    throw new Error("No worksheet templates");
  }
  const others = currentId ? entries.filter((entry) => entry.id !== currentId) : entries;
  const pool = others.length > 0 ? others : entries;
  const raw = random();
  const index = Math.min(pool.length - 1, Math.max(0, Math.floor(raw * pool.length)));
  return pool[index];
}

export function slotsFromGeneratedSections(sections: readonly GenerateSection[]): SheetSlot[] {
  return sections.map((section) => {
    const difficulty = section.settings?.difficulty;
    const seed = section.settings?.seed;
    return {
      typeId: section.type_id,
      difficulty: typeof difficulty === "number" && Number.isFinite(difficulty) ? difficulty : 0,
      seed: typeof seed === "number" && Number.isFinite(seed) ? seed : null,
    };
  });
}

/** Regenerate the shown sheet after a per-question difficulty edit. */
export function demoSectionsRequest(title: string, slots: readonly SheetSlot[]) {
  return {
    title,
    worksheet_settings: {} as Record<string, unknown>,
    sections: slots.map((slot) => ({
      type_id: slot.typeId,
      count: 1,
      settings: {
        difficulty: slot.difficulty,
        count: 1,
        ...(slot.seed != null ? { seed: slot.seed } : {}),
      },
    })),
  };
}

/** Editor link for the sheet currently on screen. Repeated topics stay repeated. */
export function demoGeneratorHref(
  title: string,
  rngSeed: number,
  slots: readonly SheetSlot[],
): string {
  const params = new URLSearchParams({
    mode: "manual",
    types: slots.map((slot) => slot.typeId).join(","),
    difficulties: slots.map((slot) => String(slot.difficulty)).join(","),
    title,
    rng_seed: String(rngSeed),
  });
  if (slots.length > 0 && slots.every((slot) => slot.seed != null)) {
    params.set("seeds", slots.map((slot) => String(slot.seed)).join(","));
  }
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

function parseSeedToken(raw: string): number | null {
  if (!/^-?\d+$/.test(raw)) return null;
  const value = Number(raw);
  return Number.isFinite(value) ? value : null;
}

/** Read a landing `mode=manual` link. Repeated type ids are separate questions. */
export function parseDemoGeneratorSearch(params: SearchParamsLike): DemoGeneratorLink | null {
  if (params.get("mode") !== "manual") return null;
  const typeIds = splitCsv(params.get("types"));
  const difficultyTokens = splitCsv(params.get("difficulties"));
  if (typeIds.length === 0 || typeIds.length !== difficultyTokens.length) return null;
  const seedTokens = splitCsv(params.get("seeds"));
  const seeds =
    seedTokens.length === 0
      ? null
      : seedTokens.length === typeIds.length
        ? seedTokens.map(parseSeedToken)
        : null;
  if (seeds?.some((seed) => seed == null)) return null;
  const slots: SheetSlot[] = [];
  for (let index = 0; index < typeIds.length; index += 1) {
    const typeId = typeIds[index];
    if (!/^[A-Za-z0-9_]+$/.test(typeId)) return null;
    const difficulty = parseDifficultyToken(difficultyTokens[index]);
    if (difficulty == null) return null;
    slots.push({
      typeId,
      difficulty,
      seed: seeds ? seeds[index] : null,
    });
  }
  const rngRaw = params.get("rng_seed");
  let rngSeed: number | null = null;
  if (rngRaw != null && rngRaw.trim() !== "") {
    const parsed = Number(rngRaw);
    if (!Number.isFinite(parsed)) return null;
    rngSeed = parsed;
  }
  const title = params.get("title")?.trim() || "Worksheet";
  return { title, rngSeed, slots };
}

/** Manual topic rows. A per-question seed replays that draw; otherwise mix the worksheet seed. */
export function demoSlotsToSections(
  slots: readonly SheetSlot[],
  rngSeed: number | null,
): TopicSection[] {
  return slots.map((slot, index) => ({
    id: `landing-${index + 1}-${slot.typeId}`,
    type_id: slot.typeId,
    count: 1,
    settings: {
      difficulty: slot.difficulty,
      count: 1,
      ...(slot.seed != null
        ? { seed: slot.seed }
        : rngSeed != null
          ? { seed: demoSlotSeed(rngSeed, index) }
          : {}),
    },
  }));
}
