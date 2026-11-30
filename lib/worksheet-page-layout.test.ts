/**
 * Run: npx tsx --test lib/worksheet-page-layout.test.ts
 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  PAGE_CONTENT_HEIGHT_PX,
  PAGE_CONTENT_WIDTH_PX,
  computeFitScales,
  estimatePageCount,
  packQuestionRows,
  packWorksheetQuestions,
  parseQuestionScale,
  questionCanShareRow,
  questionPackMetrics,
} from "./worksheet-page-layout";

const NARROW = "$3+4=$";
const NARROW_OTHER = "$8-2=$";
const GEOMETRY =
  "Find the area of a rectangle with sides 6 and 4.";
const LONG_PROMPT =
  "The school store sold pencils, notebooks, and folders to four classes each day this month, and the class that sold the most earned a prize for the total.";

describe("computeFitScales", () => {
  it("leaves scales alone when the target is auto", () => {
    const fit = computeFitScales(PAGE_CONTENT_HEIGHT_PX * 2.4, "auto");
    assert.equal(fit.spaceScale, 1);
    assert.equal(fit.fontScale, 1);
    assert.equal(fit.gapScale, 1);
    assert.equal(fit.marginScale, 1);
    assert.equal(fit.status, "auto");
    assert.equal(fit.estimatedPages, estimatePageCount(PAGE_CONTENT_HEIGHT_PX * 2.4));
    assert.equal(fit.estimatedPages, 3);
  });

  it("tightens spacing when content is taller than the target", () => {
    const fit = computeFitScales(PAGE_CONTENT_HEIGHT_PX * 3, 1);
    assert.ok(fit.spaceScale < 1);
    assert.ok(fit.status === "tight" || fit.status === "overflow");
  });
});

describe("question row packing", () => {
  it("lets a narrow question share a row", () => {
    const metrics = questionPackMetrics({ prompt_latex: NARROW });
    assert.equal(metrics.fullRow, false);
    assert.equal(questionCanShareRow(metrics.widthPx, 1), true);

    const rows = packWorksheetQuestions(
      [
        { id: "a", prompt_latex: NARROW },
        { id: "b", prompt_latex: NARROW_OTHER },
      ],
      { columnCount: 1, questionScale: 1 },
    );
    assert.equal(rows.length, 1);
    assert.deepEqual(
      rows[0].map((question) => question.id),
      ["a", "b"],
    );
  });

  it("keeps a wide prompt on its own row", () => {
    const metrics = questionPackMetrics({ prompt_latex: LONG_PROMPT });
    assert.equal(questionCanShareRow(metrics.widthPx, 1), false);
    assert.ok(metrics.widthPx > PAGE_CONTENT_WIDTH_PX / 2);

    const rows = packWorksheetQuestions(
      [
        { id: "wide", prompt_latex: LONG_PROMPT },
        { id: "narrow", prompt_latex: NARROW },
      ],
      { columnCount: 1, questionScale: 1 },
    );
    assert.deepEqual(
      rows.map((row) => row.map((question) => question.id)),
      [["wide"], ["narrow"]],
    );
  });

  it("keeps a diagram on its own row at every size", () => {
    const rows = packWorksheetQuestions(
      [
        {
          id: "fig",
          prompt_latex: NARROW,
          metadata: { diagram_svg: "<svg></svg>" },
        },
        { id: "narrow", prompt_latex: NARROW_OTHER },
      ],
      { columnCount: 1, questionScale: 0.72 },
    );
    assert.equal(questionPackMetrics({
      prompt_latex: NARROW,
      metadata: { diagram_svg: "<svg></svg>" },
    }).fullRow, true);
    assert.deepEqual(
      rows.map((row) => row.map((question) => question.id)),
      [["fig"], ["narrow"]],
    );
  });

  it("keeps a graph on its own row", () => {
    const rows = packWorksheetQuestions(
      [
        {
          id: "graph",
          prompt_latex: "Graph the line.",
          metadata: {
            graph_spec: {
              x_min: -5,
              x_max: 5,
              y_min: -5,
              y_max: 5,
              functions: ["1*x+0"],
              points: [],
            },
          },
        },
        { id: "narrow", prompt_latex: NARROW },
      ],
      { columnCount: 1, questionScale: 1 },
    );
    assert.deepEqual(rows[0].map((question) => question.id), ["graph"]);
    assert.equal(rows[0].length, 1);
  });

  it("puts a short geometry prompt on one line until the question is smaller", () => {
    const atDefault = packWorksheetQuestions(
      [
        { id: "a", prompt_latex: GEOMETRY },
        { id: "b", prompt_latex: GEOMETRY },
      ],
      { columnCount: 1, questionScale: 1 },
    );
    const smaller = packWorksheetQuestions(
      [
        { id: "a", prompt_latex: GEOMETRY },
        { id: "b", prompt_latex: GEOMETRY },
      ],
      { columnCount: 1, questionScale: 0.72 },
    );
    assert.equal(atDefault.length, 2);
    assert.equal(atDefault[0].length, 1);
    assert.equal(smaller.length, 1);
    assert.deepEqual(
      smaller[0].map((question) => question.id),
      ["a", "b"],
    );
  });

  it("does not share a question that is wider than half the row", () => {
    const rows = packQuestionRows(
      [
        { id: "wide", widthPx: 520 },
        { id: "narrow", widthPx: 160 },
      ],
      { columnCount: 1, questionScale: 1 },
    );
    assert.deepEqual(
      rows.map((row) => row.map((question) => question.id)),
      [["wide"], ["narrow"]],
    );
  });

  it("shares medium questions after the scale shrinks them", () => {
    const atDefault = packQuestionRows(
      [
        { id: "a", widthPx: 460 },
        { id: "b", widthPx: 460 },
      ],
      { columnCount: 1, questionScale: 1 },
    );
    const smaller = packQuestionRows(
      [
        { id: "a", widthPx: 460 },
        { id: "b", widthPx: 460 },
      ],
      { columnCount: 1, questionScale: 0.72 },
    );
    assert.equal(atDefault.length, 2);
    assert.equal(smaller.length, 1);
    assert.equal(smaller[0].length, 2);
    const used = 460 * 0.72 * 2 + 32;
    assert.ok(used <= PAGE_CONTENT_WIDTH_PX);
  });

  it("caps a 2-column sheet at two across until questions are smaller", () => {
    const questions = [
      { id: "a", widthPx: 180 },
      { id: "b", widthPx: 180 },
      { id: "c", widthPx: 180 },
    ];
    const atDefault = packQuestionRows(questions, { columnCount: 2, questionScale: 1 });
    const smaller = packQuestionRows(questions, { columnCount: 2, questionScale: 0.72 });
    assert.deepEqual(
      atDefault.map((row) => row.length),
      [2, 1],
    );
    assert.deepEqual(
      smaller.map((row) => row.length),
      [3],
    );
  });

  it("clamps question size into the readable range", () => {
    assert.equal(parseQuestionScale(undefined), 1);
    assert.equal(parseQuestionScale(0.85), 0.85);
    assert.equal(parseQuestionScale(0.2), 0.72);
    assert.equal(parseQuestionScale(3), 1);
  });
});
