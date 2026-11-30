import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  OPEN_WORKSHEET_IN_EDITOR_LABEL,
  demoGeneratorHref,
  demoSectionsRequest,
  demoSlotsToSections,
  parseDemoGeneratorSearch,
  pickDifferentGalleryEntry,
  slotsFromGeneratedSections,
} from "./landing-demo";
import { galleryProgressiveRequest, getGalleryEntry, listGalleryEntries } from "./worksheet-gallery";

describe("landing worksheet templates", () => {
  it("names the control that opens the sheet currently in the preview", () => {
    assert.equal(OPEN_WORKSHEET_IN_EDITOR_LABEL, "Open worksheet in generator/editor");
  });

  it("picks a different saved template, and the pool includes Geometry", () => {
    const entries = listGalleryEntries();
    assert.ok(entries.some((entry) => entry.id === "geo-basics-unit-lesson"));
    assert.ok(entries.some((entry) => entry.id === "g6-ratios-level-1"));
    const current = entries[0];
    const next = pickDifferentGalleryEntry(entries, current.id, () => 0);
    assert.notEqual(next.id, current.id);
    assert.ok(entries.some((entry) => entry.id === next.id));
    assert.equal(pickDifferentGalleryEntry([current], current.id, () => 0).id, current.id);
  });

  it("generates a gallery template instead of a five-type mix", () => {
    const entry = getGalleryEntry("g6-ratios-unit-lesson");
    assert.ok(entry);
    const request = galleryProgressiveRequest(entry, 1012);
    assert.deepEqual(request.seeds, entry.seeds);
    assert.equal(request.count, entry.count);
    assert.equal(request.worksheet_difficulty, entry.worksheetDifficulty);
    assert.equal(request.pairing, entry.pairing);
    assert.equal(request.scope, entry.scope);
    assert.deepEqual(request.topics, entry.topics);
    assert.equal(request.style, entry.style);
    assert.equal("sections" in request, false);
  });

  it("keeps repeated topics and their difficulties in the generator link", () => {
    const slots = [
      { typeId: "g6_introduction_to_ratios", difficulty: 0, seed: 1001 },
      { typeId: "g6_introduction_to_ratios", difficulty: 0.8889, seed: 2010 },
      { typeId: "g6_equivalent_ratios", difficulty: 4, seed: 3019 },
    ];
    const href = demoGeneratorHref("Grade 6: Introduction to Ratios", 1001, slots);
    const params = new URLSearchParams(href.slice(href.indexOf("?") + 1));
    assert.equal(params.get("mode"), "manual");
    const parsed = parseDemoGeneratorSearch(params);
    assert.ok(parsed);
    assert.equal(parsed.title, "Grade 6: Introduction to Ratios");
    assert.equal(parsed.rngSeed, 1001);
    assert.deepEqual(
      parsed.slots.map((slot) => [slot.typeId, slot.difficulty, slot.seed]),
      slots.map((slot) => [slot.typeId, slot.difficulty, slot.seed]),
    );
    const sections = demoSlotsToSections(parsed.slots, parsed.rngSeed);
    assert.equal(new Set(sections.map((section) => section.id)).size, 3);
    assert.deepEqual(
      sections.map((section) => [
        section.type_id,
        section.count,
        section.settings.difficulty,
        section.settings.seed,
      ]),
      slots.map((slot) => [slot.typeId, 1, slot.difficulty, slot.seed]),
    );
    const body = demoSectionsRequest(parsed.title, parsed.slots);
    assert.equal(body.sections[1].settings.difficulty, 0.8889);
    assert.equal(body.sections[0].type_id, body.sections[1].type_id);
    assert.equal("progressive" in body, false);
  });

  it("reads difficulties back from generated sections", () => {
    const slots = slotsFromGeneratedSections([
      { type_id: "calc_limits_by_direct_evaluation", count: 1, settings: { difficulty: 8, seed: 50 } },
      { type_id: "calc_limits_by_direct_evaluation", count: 1, settings: { difficulty: 12.5, seed: 1059 } },
    ]);
    assert.deepEqual(slots, [
      { typeId: "calc_limits_by_direct_evaluation", difficulty: 8, seed: 50 },
      { typeId: "calc_limits_by_direct_evaluation", difficulty: 12.5, seed: 1059 },
    ]);
  });
});
