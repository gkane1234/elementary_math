import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { getGalleryEntry } from "./worksheet-gallery";
import type { WorksheetQuestion } from "./types";
import {
  markEditedUserPreset,
  openGeneratedSheet,
  reorderEditableQuestions,
  reorderEditableSections,
  sameEditablePlan,
  sheetFromSavedPreset,
  toSavedPreset,
  withQuestionList,
  withSectionPlan,
  type EditableSheet,
} from "./editable-worksheet";
import {
  readSavedPresets,
  upsertPreset,
  writeSavedPresets,
} from "./worksheet-presets";

const SOURCE = "g6-ratios-level-1";
const SAVED_AT = "2026-11-30T12:00:00.000Z";

function question(
  id: string,
  topic: string,
  difficulty: number,
  seed: number,
): WorksheetQuestion {
  return {
    id,
    topic,
    prompt_latex: id,
    prompt_text: id,
    spacing: 1,
    generation_settings: { difficulty, seed },
  };
}

function openedSheet(): EditableSheet {
  return openGeneratedSheet({
    sourceGalleryId: SOURCE,
    title: "Ratios and rates",
    worksheet: {
      title: "Ratios and rates",
      columns: 1,
      questions: [
        question("q1", "g6_introduction_to_ratios", 1, 10),
        question("q2", "g6_equivalent_ratios", 4, 20),
        question("q3", "g6_rates", 8, 30),
      ],
    },
    apiSections: [
      { type_id: "g6_introduction_to_ratios", count: 1, settings: { difficulty: 1, seed: 10 } },
      { type_id: "g6_equivalent_ratios", count: 1, settings: { difficulty: 4, seed: 20 } },
      { type_id: "g6_rates", count: 1, settings: { difficulty: 8, seed: 30 } },
    ],
    idAt: (index, typeId) => `row-${index + 1}-${typeId}`,
  });
}

function memoryStorage(): Storage {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => {
      data.set(key, value);
    },
    removeItem: (key: string) => {
      data.delete(key);
    },
    clear: () => {
      data.clear();
    },
    key: (index: number) => Array.from(data.keys())[index] ?? null,
    get length() {
      return data.size;
    },
  };
}

function orderOf(sheet: EditableSheet): string[] {
  return sheet.worksheet.questions.map((entry) => entry.topic);
}

function difficultiesOf(sheet: EditableSheet): Array<string | number | boolean | undefined> {
  return sheet.sections.map((section) => section.settings.difficulty);
}

describe("openGeneratedSheet", () => {
  it("builds one section per question and stays on the gallery id until edited", () => {
    const sheet = openedSheet();
    assert.equal(sheet.presetId, null);
    assert.equal(sheet.sourceGalleryId, SOURCE);
    assert.equal(sheet.sections.length, 3);
    assert.deepEqual(
      sheet.sections.map((section) => section.count),
      [1, 1, 1],
    );
    assert.deepEqual(
      sheet.worksheet.questions.map((entry) => entry.sectionId),
      sheet.sections.map((section) => section.id),
    );
    assert.deepEqual(difficultiesOf(sheet), [1, 4, 8]);
  });

  it("splits a grouped section into one row per question", () => {
    const sheet = openGeneratedSheet({
      sourceGalleryId: SOURCE,
      title: "Grouped",
      worksheet: {
        title: "Grouped",
        columns: 1,
        questions: [
          question("a", "g6_introduction_to_ratios", 2, 5),
          question("b", "g6_rates", 6, 6),
        ],
      },
      apiSections: [
        { type_id: "g6_introduction_to_ratios", count: 2, settings: { difficulty: 2, seed: 5 } },
      ],
      idAt: (index) => `split-${index + 1}`,
    });
    assert.deepEqual(
      sheet.sections.map((section) => [section.type_id, section.count, section.settings.difficulty]),
      [
        ["g6_introduction_to_ratios", 1, 2],
        ["g6_rates", 1, 6],
      ],
    );
  });
});

describe("editing marks a user preset", () => {
  it("reordering sections assigns an id distinct from the source gallery", () => {
    const sheet = openedSheet();
    const edited = reorderEditableSections(sheet, 0, sheet.sections.length, "saved_user");
    assert.equal(edited.presetId, "saved_user");
    assert.notEqual(edited.presetId, SOURCE);
    assert.deepEqual(orderOf(edited), [
      "g6_equivalent_ratios",
      "g6_rates",
      "g6_introduction_to_ratios",
    ]);
    assert.deepEqual(
      edited.worksheet.questions.map((entry) => entry.id),
      ["q2", "q3", "q1"],
    );
    assert.deepEqual(difficultiesOf(edited), [4, 8, 1]);
  });

  it("reordering questions with moveQuestion follows that order and keeps the same preset id", () => {
    const sheet = openedSheet();
    const first = reorderEditableSections(sheet, 0, sheet.sections.length, "saved_user");
    const second = reorderEditableQuestions(first, 0, 0, "saved_other");
    assert.equal(second.sheet.presetId, "saved_user");
    assert.equal(second.settingsChanged, false);

    const moved = reorderEditableQuestions(sheet, 2, 0, "saved_moved");
    assert.equal(moved.sheet.presetId, "saved_moved");
    assert.notEqual(moved.sheet.presetId, SOURCE);
    assert.deepEqual(
      moved.sheet.worksheet.questions.map((entry) => entry.id),
      ["q3", "q1", "q2"],
    );
    assert.deepEqual(orderOf(moved.sheet), [
      "g6_rates",
      "g6_introduction_to_ratios",
      "g6_equivalent_ratios",
    ]);
    assert.deepEqual(
      moved.sheet.sections.map((section) => section.type_id),
      orderOf(moved.sheet),
    );
    assert.deepEqual(difficultiesOf(moved.sheet), [8, 1, 4]);
  });

  it("editing a topic and difficulty marks the copy and does not reuse the gallery id", () => {
    const sheet = openedSheet();
    const nextSections = sheet.sections.map((section, index) =>
      index === 1
        ? { ...section, type_id: "g6_rates", settings: { ...section.settings, difficulty: 15 } }
        : section,
    );
    const edited = withSectionPlan(sheet, nextSections, "saved_edit");
    assert.equal(edited.presetId, "saved_edit");
    assert.notEqual(edited.presetId, sheet.sourceGalleryId);
    assert.equal(edited.sections[1]?.type_id, "g6_rates");
    assert.equal(edited.sections[1]?.settings.difficulty, 15);

    const changedQuestion = sheet.worksheet.questions.map((entry, index) =>
      index === 0
        ? { ...entry, generation_settings: { ...entry.generation_settings, difficulty: 19 } }
        : entry,
    );
    const fromQuestion = withQuestionList(sheet, changedQuestion, SOURCE);
    assert.notEqual(fromQuestion.sheet.presetId, SOURCE);
    assert.equal(fromQuestion.sheet.presetId, `saved_${SOURCE}`);
    assert.equal(fromQuestion.settingsChanged, true);
    assert.equal(fromQuestion.sheet.sections[0]?.settings.difficulty, 19);
  });

  it("refuses a preset id that is the source gallery id", () => {
    assert.equal(markEditedUserPreset(SOURCE, null, SOURCE), `saved_${SOURCE}`);
    assert.notEqual(markEditedUserPreset(SOURCE, null, SOURCE), SOURCE);
    const preset = toSavedPreset(openedSheet(), SAVED_AT, SOURCE);
    assert.equal(preset.id, `saved_${SOURCE}`);
    assert.notEqual(preset.id, SOURCE);
  });
});

describe("save then load", () => {
  it("returns the same title, topics, order, and difficulties", () => {
    const catalogTitle = getGalleryEntry(SOURCE)?.title;
    const sheet = openedSheet();
    const edited = reorderEditableQuestions(sheet, 2, 0, "saved_roundtrip").sheet;
    const preset = toSavedPreset(edited, SAVED_AT, "saved_unused");
    const storage = memoryStorage();
    writeSavedPresets(storage, upsertPreset(readSavedPresets(storage), preset));
    const loadedPresets = readSavedPresets(storage);

    assert.equal(loadedPresets.length, 1);
    assert.equal(loadedPresets[0]?.id, "saved_roundtrip");
    assert.notEqual(loadedPresets[0]?.id, SOURCE);
    assert.equal(getGalleryEntry(SOURCE)?.title, catalogTitle);
    assert.equal(
      getGalleryEntry(SOURCE)?.seeds.includes("g6_introduction_to_ratios"),
      true,
    );

    const loaded = sheetFromSavedPreset(loadedPresets[0]!);
    assert.equal(sameEditablePlan(loaded, edited), true);
    assert.equal(loaded.worksheet.title, "Ratios and rates");
    assert.deepEqual(orderOf(loaded), orderOf(edited));
    assert.deepEqual(difficultiesOf(loaded), [8, 1, 4]);
    assert.deepEqual(
      loaded.worksheet.questions.map((entry) => entry.generation_settings.difficulty),
      [8, 1, 4],
    );
    assert.deepEqual(loadedPresets[0]?.topics, ["g6_rates", "g6_introduction_to_ratios", "g6_equivalent_ratios"]);
    assert.deepEqual(loaded.sections.map((section) => section.type_id), loadedPresets[0]?.topics);
  });
});
