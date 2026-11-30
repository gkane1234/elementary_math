import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEMO_DIFFICULTY_STEP,
  OPEN_WORKSHEET_IN_EDITOR_LABEL,
  canShiftSheetDifficulties,
  demoGeneratorHref,
  demoSectionsRequest,
  demoSlotsToSections,
  parseDemoGeneratorSearch,
  pickDifferentGalleryEntry,
  redrawOpenedSheetSections,
  shiftSheetDifficulties,
  slotsFromGeneratedSections,
} from "./landing-demo";
import { settingsForRedraw } from "./worksheet";
import { sectionRequiresRegenerate } from "./worksheet-sync";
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

  it("steps easier and harder without changing the template's topics", () => {
    assert.equal(DEMO_DIFFICULTY_STEP, 5);
    const slots = [
      { typeId: "g6_introduction_to_ratios", difficulty: 0, seed: 1001 },
      { typeId: "g6_introduction_to_ratios", difficulty: 0.8889, seed: 2010 },
      { typeId: "g6_equivalent_ratios", difficulty: 22, seed: 3019 },
    ];
    const harder = shiftSheetDifficulties(slots, 1);
    assert.deepEqual(
      harder.map((slot) => slot.typeId),
      slots.map((slot) => slot.typeId),
    );
    assert.deepEqual(
      harder.map((slot) => slot.seed),
      slots.map((slot) => slot.seed),
    );
    assert.deepEqual(
      harder.map((slot) => slot.difficulty),
      [5, 5.8889, 25],
    );
    const easier = shiftSheetDifficulties(slots, -1);
    assert.deepEqual(
      easier.map((slot) => slot.difficulty),
      [0, 0, 17],
    );
    const roundTrip = shiftSheetDifficulties(shiftSheetDifficulties(
      [
        { typeId: "g6_equivalent_ratios", difficulty: 3, seed: 11 },
        { typeId: "g6_equivalent_ratios", difficulty: 8, seed: 12 },
      ],
      1,
    ), -1);
    assert.deepEqual(
      roundTrip.map((slot) => slot.difficulty),
      [3, 8],
    );
    assert.equal(
      canShiftSheetDifficulties(
        slots.map((slot) => ({ ...slot, difficulty: 0 })),
        -1,
      ),
      false,
    );
    assert.equal(
      canShiftSheetDifficulties(
        slots.map((slot) => ({ ...slot, difficulty: 25 })),
        1,
      ),
      false,
    );
    assert.equal(canShiftSheetDifficulties(slots, 1), true);
    assert.equal(canShiftSheetDifficulties([], 1), false);
  });

  it("regenerates an opened sheet onto new seeds with the same topics and difficulties", () => {
    const slots = [
      { typeId: "g6_introduction_to_ratios", difficulty: 0, seed: 1001 },
      { typeId: "g6_introduction_to_ratios", difficulty: 0.8889, seed: 2010 },
      { typeId: "g6_equivalent_ratios", difficulty: 4, seed: 3019 },
    ];
    const href = demoGeneratorHref("Grade 6: Introduction to Ratios", 1001, slots);
    const params = new URLSearchParams(href.slice(href.indexOf("?") + 1));
    const parsed = parseDemoGeneratorSearch(params);
    assert.ok(parsed);
    const opened = demoSlotsToSections(parsed.slots, parsed.rngSeed);
    const redrawn = redrawOpenedSheetSections(opened, 9090);
    assert.deepEqual(
      redrawn.map((section) => [section.type_id, section.count, section.settings.difficulty]),
      opened.map((section) => [section.type_id, section.count, section.settings.difficulty]),
    );
    assert.deepEqual(
      redrawn.map((section) => section.id),
      opened.map((section) => section.id),
    );
    assert.notDeepEqual(
      redrawn.map((section) => section.settings.seed),
      opened.map((section) => section.settings.seed),
    );
    assert.deepEqual(
      redrawn.map((section) => section.settings.seed),
      [9090, 10099, 11108],
    );
    for (let index = 0; index < opened.length; index += 1) {
      assert.equal(sectionRequiresRegenerate(opened[index], opened[index]), false);
      assert.equal(sectionRequiresRegenerate(redrawn[index], opened[index]), true);
    }
    const replay = settingsForRedraw(
      { difficulty: 4, seed: 3019, count: 3, _batch_index: 0 },
      555,
    );
    assert.equal(replay.difficulty, 4);
    assert.equal(replay.seed, 555);
    assert.equal(replay.count, 1);
    assert.equal("_batch_index" in replay, false);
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
