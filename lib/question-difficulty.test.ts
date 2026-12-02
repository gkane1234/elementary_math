/**
 * Run: node --experimental-strip-types --test lib/question-difficulty.test.ts
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import {
  adjustQuestionDifficulty,
  applyQuestionDifficulty,
  canNudgeQuestionDifficulty,
  canStepQuestionDifficulty,
  difficultyHue,
  formatQuestionDifficulty,
  nudgeQuestionDifficulty,
  parseQuestionDifficultyInput,
  questionDifficultyNudge,
  readQuestionDifficulty,
  stepQuestionDifficulty,
  withQuestionDifficulty,
} from "./question-difficulty";

const cssPath = path.join(path.dirname(fileURLToPath(import.meta.url)), "../app/globals.css");

function printCss(css: string): string {
  const start = css.search(/@media\s+print\s*\{/);
  assert.ok(start >= 0, "globals.css has an @media print block");
  const nextMedia = css.indexOf("\n@media", start + 1);
  return nextMedia === -1 ? css.slice(start) : css.slice(start, nextMedia);
}

describe("stepQuestionDifficulty", () => {
  it("decreases and increases difficulty by one within 0–25", () => {
    assert.equal(stepQuestionDifficulty(8, "easier"), 7);
    assert.equal(stepQuestionDifficulty(8, "harder"), 9);
    assert.ok(stepQuestionDifficulty(8, "easier") < 8);
    assert.ok(stepQuestionDifficulty(8, "harder") > 8);
    assert.equal(stepQuestionDifficulty(4.2, "harder"), 5.2);
    assert.equal(stepQuestionDifficulty(4.2, "easier"), 3.2);
  });

  it("clamps easier at 0 and harder at 25", () => {
    assert.equal(stepQuestionDifficulty(0, "easier"), 0);
    assert.equal(stepQuestionDifficulty(0.4, "easier"), 0);
    assert.equal(stepQuestionDifficulty(-4, "easier"), 0);
    assert.equal(stepQuestionDifficulty(25, "harder"), 25);
    assert.equal(stepQuestionDifficulty(24.2, "harder"), 25);
    assert.equal(stepQuestionDifficulty(40, "harder"), 25);
    assert.equal(stepQuestionDifficulty(40, "easier"), 24);
    assert.equal(stepQuestionDifficulty(0, "harder"), 1);
    assert.equal(stepQuestionDifficulty(25, "easier"), 24);
    assert.equal(canStepQuestionDifficulty(0, "easier"), false);
    assert.equal(canStepQuestionDifficulty(0, "harder"), true);
    assert.equal(canStepQuestionDifficulty(25, "harder"), false);
    assert.equal(canStepQuestionDifficulty(25, "easier"), true);
    assert.equal(canStepQuestionDifficulty(24.2, "harder"), true);
  });

  it("does not return settings when the step would leave difficulty unchanged", () => {
    assert.equal(adjustQuestionDifficulty({ difficulty: 0, seed: 4 }, "easier"), null);
    assert.equal(adjustQuestionDifficulty({ difficulty: 25, seed: 4 }, "harder"), null);
    assert.equal(adjustQuestionDifficulty({}, "easier"), null);

    const harder = adjustQuestionDifficulty({ difficulty: 0, seed: 9, count: 1 }, "harder");
    assert.ok(harder);
    assert.equal(harder.difficulty, 1);
    assert.equal(harder.settings.difficulty, 1);
    assert.notEqual(harder.settings.seed, 9);
    assert.equal(typeof harder.settings.seed, "number");
    assert.notEqual(harder.difficulty, 0);

    const easier = adjustQuestionDifficulty({ difficulty: 12.5, seed: 3 }, "easier");
    assert.ok(easier);
    assert.equal(easier.difficulty, 11.5);
    assert.ok(easier.difficulty < 12.5);
  });
});

describe("nudgeQuestionDifficulty", () => {
  it("moves by half a point and clamps at 0 and 25", () => {
    assert.equal(questionDifficultyNudge(), 0.5);
    assert.equal(nudgeQuestionDifficulty(0, "harder"), 0.5);
    assert.equal(nudgeQuestionDifficulty(0, "easier"), 0);
    assert.equal(nudgeQuestionDifficulty(8, "harder"), 8.5);
    assert.equal(nudgeQuestionDifficulty(8, "easier"), 7.5);
    assert.equal(nudgeQuestionDifficulty(6.3, "harder"), 6.8);
    assert.equal(nudgeQuestionDifficulty(6.3, "easier"), 5.8);
    assert.equal(nudgeQuestionDifficulty(24.7, "harder"), 25);
    assert.equal(nudgeQuestionDifficulty(25, "harder"), 25);
    assert.equal(nudgeQuestionDifficulty(0.2, "easier"), 0);
    assert.equal(canNudgeQuestionDifficulty(0, "easier"), false);
    assert.equal(canNudgeQuestionDifficulty(0, "harder"), true);
    assert.equal(canNudgeQuestionDifficulty(25, "harder"), false);
    assert.equal(canNudgeQuestionDifficulty(25, "easier"), true);
  });

  it("accepts a typed decimal and ignores a value that is already set", () => {
    assert.equal(parseQuestionDifficultyInput(" 8.8 "), 8.8);
    assert.equal(parseQuestionDifficultyInput("30"), 25);
    assert.equal(parseQuestionDifficultyInput(""), null);
    assert.equal(parseQuestionDifficultyInput("nope"), null);

    const typed = applyQuestionDifficulty({ difficulty: 8, seed: 4, count: 2 }, 8.8);
    assert.ok(typed);
    assert.equal(typed.difficulty, 8.8);
    assert.equal(typed.settings.difficulty, 8.8);
    assert.notEqual(typed.settings.seed, 4);

    assert.equal(applyQuestionDifficulty({ difficulty: 8.8, seed: 1 }, 8.8), null);
    assert.equal(applyQuestionDifficulty({ difficulty: 8, seed: 1 }, Number.NaN), null);

    const fromEmpty = applyQuestionDifficulty({ seed: 2 }, 3.5);
    assert.ok(fromEmpty);
    assert.equal(fromEmpty.difficulty, 3.5);
    assert.equal(fromEmpty.settings.difficulty, 3.5);
  });
});

describe("question difficulty settings", () => {
  it("reads conceptual difficulty ahead of the legacy difficulty field", () => {
    assert.equal(readQuestionDifficulty({ generation_settings: { difficulty: 7 } }), 7);
    assert.equal(
      readQuestionDifficulty({
        generation_settings: { conceptual_difficulty: 11, difficulty: 2 },
      }),
      11,
    );
    assert.equal(readQuestionDifficulty({ generation_settings: { difficulty_tier: "medium" } }), 8);
    assert.equal(readQuestionDifficulty({ generation_settings: { difficulty: "easy" } }), 3);
    assert.equal(readQuestionDifficulty({ generation_settings: {} }), null);
    assert.equal(
      readQuestionDifficulty({
        generation_settings: {},
        metadata: { generation_settings: { difficulty: 6 } },
      }),
      6,
    );
  });

  it("writes the new difficulty and leaves spec difficulty in place", () => {
    const single = withQuestionDifficulty({ difficulty: 4, seed: 3, spec_difficulty: 2 }, 5);
    assert.equal(single.difficulty, 5);
    assert.equal(single.seed, 3);
    assert.equal(single.spec_difficulty, 2);
    assert.equal("conceptual_difficulty" in single, false);

    const dual = withQuestionDifficulty(
      { difficulty: 4, conceptual_difficulty: 9, spec_difficulty: 1, seed: 8 },
      10,
    );
    assert.equal(dual.difficulty, 10);
    assert.equal(dual.conceptual_difficulty, 10);
    assert.equal(dual.spec_difficulty, 1);
    assert.equal(dual.seed, 8);

    const redraw = adjustQuestionDifficulty(
      { difficulty: 4, seed: 8, conceptual_seed: 3, spec_difficulty: 1 },
      "harder",
    );
    assert.ok(redraw);
    assert.equal(redraw.settings.difficulty, 5);
    assert.notEqual(redraw.settings.seed, 8);
    assert.notEqual(redraw.settings.conceptual_seed, 3);
    assert.equal(redraw.settings.spec_difficulty, 1);
  });

  it("colors low difficulty calm and high difficulty warm", () => {
    const low = difficultyHue(0);
    const mid = difficultyHue(12);
    const high = difficultyHue(25);
    assert.ok(low > mid);
    assert.ok(mid > high);
    assert.ok(low >= 180);
    assert.ok(high < 40);
    assert.equal(formatQuestionDifficulty(4), "4");
    assert.equal(formatQuestionDifficulty(4.25), "4.25");
  });
});

describe("print CSS", () => {
  it("lets the editable worksheet page receive clicks on the difficulty pill", () => {
    const css = readFileSync(cssPath, "utf8");
    const inert = css.indexOf(".worksheet-print-preview-shell.is-worksheet-page {");
    const live = css.indexOf(".is-worksheet-page.is-editable-page");
    assert.ok(inert >= 0, "letter page shell disables pointer events");
    assert.ok(live > inert, "editable page re-enables clicks after that rule");
    assert.match(css.slice(live, live + 240), /pointer-events:\s*auto/);
  });

  it("lets the landing worksheet difficulty pill receive clicks", () => {
    const css = readFileSync(cssPath, "utf8");
    const inert = css.indexOf(".worksheet-print-preview-shell.is-worksheet-page {");
    const pill = css.indexOf(".is-worksheet-page .question-difficulty-badge");
    assert.ok(inert >= 0, "letter page shell disables pointer events");
    assert.ok(pill > inert, "landing pill re-enables clicks after that rule");
    assert.match(css.slice(pill, pill + 280), /pointer-events:\s*auto/);
  });

  it("hides the difficulty badge in @media print", () => {
    const css = readFileSync(cssPath, "utf8");
    const print = printCss(css);
    assert.match(
      print,
      /\.question-difficulty-badge\b[^{]*\{[^}]*display\s*:\s*none\s*!important/,
    );
    const screenBadge = css.slice(0, css.search(/@media\s+print\s*\{/));
    assert.match(screenBadge, /\.question-difficulty-badge\b/);
    assert.doesNotMatch(
      screenBadge,
      /\.question-difficulty-badge\b[^{]*\{[^}]*display\s*:\s*none/,
    );
  });
});
