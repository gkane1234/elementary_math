/**
 * A generated or included worksheet becomes a manual topic list: one section
 * per question, in the same order. Editing or reordering assigns a user preset
 * id that is distinct from the source gallery id. Saving stores that copy.
 */

import type { GenerateSection, TopicSection, WorksheetDraft, WorksheetQuestion } from "./types";
import { moveSection } from "./sections";
import { moveQuestion } from "./worksheet";
import { reorderQuestionsBySections, sectionContentKey } from "./worksheet-sync";
import { topicsOnWorksheet, type SavedWorksheetPreset } from "./worksheet-presets";

export type EditableSheet = {
  /** Gallery id this sheet was opened from. Empty for a hand-built set or a saved copy. */
  sourceGalleryId: string;
  /** User preset id. Null until the sheet is edited or saved. Never equal to sourceGalleryId. */
  presetId: string | null;
  title: string;
  sections: TopicSection[];
  worksheet: WorksheetDraft;
};

export function markEditedUserPreset(
  sourceGalleryId: string,
  currentPresetId: string | null,
  nextPresetId: string,
): string {
  if (currentPresetId && currentPresetId !== sourceGalleryId) return currentPresetId;
  if (nextPresetId && nextPresetId !== sourceGalleryId) return nextPresetId;
  const suffix = sourceGalleryId.trim() || "worksheet";
  return `saved_${suffix}`;
}

function scalarSettings(
  settings: Record<string, unknown> | undefined,
): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  if (!settings) return out;
  for (const [key, value] of Object.entries(settings)) {
    if (key === "max_columns") continue;
    if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
      out[key] = value;
    }
  }
  return out;
}

function sameSettings(
  left: Record<string, string | number | boolean>,
  right: Record<string, string | number | boolean>,
): boolean {
  const keys = new Set([...Object.keys(left), ...Object.keys(right)]);
  for (const key of keys) {
    if (left[key] !== right[key]) return false;
  }
  return true;
}

function expandedSlots(
  apiSections: readonly GenerateSection[] | undefined,
): Array<{ type_id: string; settings: Record<string, string | number | boolean> }> {
  const slots: Array<{ type_id: string; settings: Record<string, string | number | boolean> }> = [];
  for (const section of apiSections ?? []) {
    const raw = section.count;
    const count = typeof raw === "number" && Number.isFinite(raw) ? Math.max(0, Math.floor(raw)) : 1;
    if (count === 0) continue;
    const settings = scalarSettings(section.settings);
    for (let index = 0; index < count; index += 1) {
      slots.push({ type_id: section.type_id, settings });
    }
  }
  return slots;
}

/** One manual section per question, stamped onto that question. */
export function manualSectionsFromQuestions(
  questions: readonly WorksheetQuestion[],
  apiSections: readonly GenerateSection[] | undefined,
  idAt: (index: number, typeId: string) => string = (index) => `opened-${index + 1}`,
): { sections: TopicSection[]; questions: WorksheetQuestion[] } {
  const slots = expandedSlots(apiSections);
  const useSlots = slots.length === questions.length && questions.length > 0;
  const sections: TopicSection[] = [];
  const stamped: WorksheetQuestion[] = [];

  questions.forEach((question, index) => {
    const slot = useSlots ? slots[index] : undefined;
    const typeId = question.topic || slot?.type_id || "topic";
    const settings: Record<string, string | number | boolean> = {
      ...(slot?.settings ?? {}),
      ...scalarSettings(question.generation_settings),
      count: 1,
    };
    const section: TopicSection = {
      id: idAt(index, typeId),
      type_id: typeId,
      count: 1,
      settings,
    };
    sections.push(section);
    stamped.push({ ...question, topic: typeId, sectionId: section.id });
  });

  return { sections, questions: stamped };
}

export function openGeneratedSheet(args: {
  sourceGalleryId: string;
  title: string;
  worksheet: WorksheetDraft;
  apiSections?: readonly GenerateSection[];
  idAt?: (index: number, typeId: string) => string;
}): EditableSheet {
  const title = args.title.trim() || args.worksheet.title || "Worksheet";
  const manual = manualSectionsFromQuestions(args.worksheet.questions, args.apiSections, args.idAt);
  return {
    sourceGalleryId: args.sourceGalleryId,
    presetId: null,
    title,
    sections: manual.sections,
    worksheet: {
      ...args.worksheet,
      title,
      questions: manual.questions,
    },
  };
}

function withPreset(sheet: EditableSheet, nextPresetId: string): EditableSheet {
  return {
    ...sheet,
    presetId: markEditedUserPreset(sheet.sourceGalleryId, sheet.presetId, nextPresetId),
  };
}

/** Section list changed. Question order follows the sections. Removed sections drop their questions. */
export function withSectionPlan(
  sheet: EditableSheet,
  sections: TopicSection[],
  nextPresetId: string,
): EditableSheet {
  const allowed = new Set(sections.map((section) => section.id));
  const kept = sheet.worksheet.questions.filter(
    (question) => !question.sectionId || allowed.has(question.sectionId),
  );
  return {
    ...withPreset(sheet, nextPresetId),
    sections,
    worksheet: {
      ...sheet.worksheet,
      questions: reorderQuestionsBySections(kept, sections),
    },
  };
}

export function reorderEditableSections(
  sheet: EditableSheet,
  fromIndex: number,
  toIndex: number,
  nextPresetId: string,
): EditableSheet {
  return withSectionPlan(sheet, moveSection(sheet.sections, fromIndex, toIndex), nextPresetId);
}

/**
 * Question list changed (reorder, regenerate, settings, remove).
 * Sections follow the questions. Returns whether a section's topic or settings changed,
 * which would otherwise make the manual sync regenerate those questions.
 */
export function withQuestionList(
  sheet: EditableSheet,
  questions: WorksheetQuestion[],
  nextPresetId: string,
): { sheet: EditableSheet; settingsChanged: boolean } {
  const aligned = alignSectionsToQuestions(sheet.sections, questions);
  return {
    settingsChanged: aligned.settingsChanged,
    sheet: {
      ...withPreset(sheet, nextPresetId),
      sections: aligned.sections,
      worksheet: {
        ...sheet.worksheet,
        questions: aligned.questions,
      },
    },
  };
}

export function reorderEditableQuestions(
  sheet: EditableSheet,
  fromIndex: number,
  toIndex: number,
  nextPresetId: string,
): { sheet: EditableSheet; settingsChanged: boolean } {
  return withQuestionList(
    sheet,
    moveQuestion(sheet.worksheet.questions, fromIndex, toIndex),
    nextPresetId,
  );
}

function alignSectionsToQuestions(
  sections: readonly TopicSection[],
  questions: readonly WorksheetQuestion[],
): { sections: TopicSection[]; questions: WorksheetQuestion[]; settingsChanged: boolean } {
  const byId = new Map(sections.map((section) => [section.id, section]));
  const groups = new Map<string, WorksheetQuestion[]>();
  const order: string[] = [];
  const nextQuestions: WorksheetQuestion[] = [];
  let settingsChanged = false;

  for (const question of questions) {
    const known = question.sectionId ? byId.get(question.sectionId) : undefined;
    if (!known) {
      const id = `section-${question.id}`;
      const created: TopicSection = {
        id,
        type_id: question.topic,
        count: 1,
        settings: { ...scalarSettings(question.generation_settings), count: 1 },
      };
      byId.set(id, created);
      order.push(id);
      groups.set(id, [question]);
      nextQuestions.push({ ...question, sectionId: id });
      settingsChanged = true;
      continue;
    }
    if (!groups.has(known.id)) {
      groups.set(known.id, []);
      order.push(known.id);
    }
    groups.get(known.id)?.push(question);
    nextQuestions.push(question);
  }

  const nextSections: TopicSection[] = [];
  for (const id of order) {
    const section = byId.get(id);
    const group = groups.get(id) ?? [];
    if (!section) continue;
    let updated = section;
    if (group.length !== section.count) {
      updated = { ...updated, count: group.length };
    }
    if (group.length === 1) {
      const question = group[0];
      const settings = {
        ...section.settings,
        ...scalarSettings(question.generation_settings),
        count: 1,
      };
      const topic = question.topic || section.type_id;
      if (topic !== section.type_id || !sameSettings(section.settings, settings)) {
        settingsChanged = true;
        updated = { ...updated, type_id: topic, settings };
      }
    }
    nextSections.push(updated);
  }

  return { sections: nextSections, questions: nextQuestions, settingsChanged };
}

export function toSavedPreset(
  sheet: EditableSheet,
  savedAt: string,
  fallbackId: string,
): SavedWorksheetPreset {
  const id = markEditedUserPreset(sheet.sourceGalleryId, sheet.presetId, fallbackId);
  const title = sheet.worksheet.title.trim() || sheet.title.trim() || "Saved worksheet";
  const sections = sheet.sections.map((section) => ({
    ...section,
    settings: { ...section.settings },
  }));
  const worksheet: WorksheetDraft = {
    ...sheet.worksheet,
    title,
    questions: sheet.worksheet.questions.map((question) => ({ ...question })),
  };
  return {
    id,
    title,
    savedAt,
    worksheet,
    sections,
    topics: topicsOnWorksheet(worksheet, sections),
  };
}

export function sheetFromSavedPreset(preset: SavedWorksheetPreset): EditableSheet {
  const title = preset.worksheet.title || preset.title;
  return {
    sourceGalleryId: "",
    presetId: preset.id,
    title,
    sections: preset.sections.map((section) => ({
      ...section,
      settings: { ...section.settings },
    })),
    worksheet: {
      ...preset.worksheet,
      title,
      questions: preset.worksheet.questions.map((question) => ({ ...question })),
    },
  };
}

/** True when two sheets still describe the same manual plan (ids, topics, order, difficulties). */
export function sameEditablePlan(left: EditableSheet, right: EditableSheet): boolean {
  return sectionContentKey(left.sections) === sectionContentKey(right.sections)
    && left.sections.map((section) => section.id).join("|") === right.sections.map((section) => section.id).join("|")
    && left.worksheet.questions.map((question) => `${question.id}:${question.topic}:${question.sectionId ?? ""}`).join("|")
      === right.worksheet.questions.map((question) => `${question.id}:${question.topic}:${question.sectionId ?? ""}`).join("|");
}
