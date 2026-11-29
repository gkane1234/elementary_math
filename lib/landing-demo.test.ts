import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEMO_QUESTION_COUNT,
  DEMO_TYPES,
  DEMO_WORKSHEET_TITLE,
  defaultDemoDifficulties,
  demoGeneratorHref,
  demoSectionsRequest,
  demoSlotSeed,
  demoSlotsToSections,
  parseDemoGeneratorSearch,
  pickDemoSheet,
} from "./landing-demo";

describe("landing demo sheet", () => {
  it("sends five distinct types, one question each, with that question's difficulty", () => {
    const sheet = pickDemoSheet();
    assert.equal(sheet.length, DEMO_QUESTION_COUNT);
    assert.equal(DEMO_QUESTION_COUNT, 5);
    assert.equal(new Set(sheet.map((slot) => slot.type.id)).size, sheet.length);
    for (const slot of sheet) {
      assert.ok(DEMO_TYPES.some((type) => type.id === slot.type.id));
    }
    assert.deepEqual(
      sheet.map((slot) => slot.difficulty),
      defaultDemoDifficulties(),
    );
    assert.deepEqual(defaultDemoDifficulties(), [0, 5, 10, 15, 20]);

    const body = demoSectionsRequest(sheet, 99);
    assert.equal("progressive" in body, false);
    assert.equal(body.sections.length, 5);
    for (const [index, section] of body.sections.entries()) {
      assert.equal(section.count, 1);
      assert.equal(section.type_id, sheet[index].type.id);
      assert.equal(section.settings.difficulty, sheet[index].difficulty);
      assert.equal(section.settings.count, 1);
      assert.equal(section.settings.seed, demoSlotSeed(99, index));
      if (index > 0) assert.notEqual(section.settings.seed, 99);
      assert.equal("include_related" in section.settings, false);
      assert.equal("max_topics" in section.settings, false);
    }

    const next = pickDemoSheet(sheet.map((slot) => slot.type.id));
    const overlap = next.filter((slot) =>
      sheet.some((current) => current.type.id === slot.type.id),
    );
    assert.equal(overlap.length, 0);
    assert.deepEqual(
      next.map((slot) => slot.difficulty),
      [0, 5, 10, 15, 20],
    );
  });

  it("keeps five types and their difficulties in the generator link", () => {
    const sheet = pickDemoSheet();
    sheet[0] = { ...sheet[0], difficulty: 0 };
    sheet[2] = { ...sheet[2], difficulty: 12 };
    const href = demoGeneratorHref(sheet, 12345);
    const params = new URLSearchParams(href.slice(href.indexOf("?") + 1));
    assert.equal(params.get("mode"), "manual");
    const parsed = parseDemoGeneratorSearch(params);
    assert.ok(parsed);
    assert.equal(parsed.title, DEMO_WORKSHEET_TITLE);
    assert.equal(parsed.rngSeed, 12345);
    assert.deepEqual(
      parsed.slots.map((slot) => [slot.typeId, slot.difficulty]),
      sheet.map((slot) => [slot.type.id, slot.difficulty]),
    );
    const sections = demoSlotsToSections(parsed.slots, parsed.rngSeed);
    assert.deepEqual(
      sections.map((section) => [
        section.type_id,
        section.count,
        section.settings.difficulty,
        section.settings.seed,
      ]),
      sheet.map((slot, index) => [slot.type.id, 1, slot.difficulty, demoSlotSeed(12345, index)]),
    );
  });

  it("does not treat a one-topic progressive link as this sheet", () => {
    const params = new URLSearchParams({
      mode: "progressive",
      seed: "g6_introduction_to_ratios",
      count: "5",
      include_related: "0",
      max_topics: "1",
    });
    assert.equal(parseDemoGeneratorSearch(params), null);
  });
});
