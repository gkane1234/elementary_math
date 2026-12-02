import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  MAX_CHECKOUT_BODY_BYTES,
  MAX_QUESTION_STRING_LENGTH,
  MAX_WORKSHEET_BODY_BYTES,
  MAX_WORKSHEET_QUESTIONS,
  MAX_WORKSHEET_TITLE_LENGTH,
  readBoundedJsonBody,
} from "./worksheet-validation";
import { POST as saveWorksheet } from "../app/api/worksheets/route";

function makeValidWorksheet(questionCount = 2) {
  return {
    title: "Linear Equations Practice",
    questions: Array.from({ length: questionCount }, (_, idx) => ({
      type_id: "a1_linear_equations",
      topic: "Linear equations",
      prompt_latex: `Solve for $x$: $2x + ${idx + 1} = 9$`,
      answer_latex: `x = ${4 - idx / 2}`,
    })),
  };
}

describe("readBoundedJsonBody", () => {
  it("rejects oversized Content-Length header with 413", async () => {
    const req = new Request("http://localhost/api/worksheets", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Content-Length": String(MAX_CHECKOUT_BODY_BYTES + 1),
      },
      body: JSON.stringify({ worksheet_id: "ws_1" }),
    });
    const res = await readBoundedJsonBody(req, MAX_CHECKOUT_BODY_BYTES);
    assert.equal(res.ok, false);
    if (!res.ok) assert.equal(res.status, 413);
  });
});

describe("POST /api/worksheets limits", () => {
  it("rejects payloads larger than MAX_WORKSHEET_BODY_BYTES with 413", async () => {
    const huge = "x".repeat(MAX_WORKSHEET_BODY_BYTES + 64);
    const req = new Request("http://localhost/api/worksheets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        worksheet: {
          title: "Huge",
          questions: [{ prompt_latex: huge }],
        },
      }),
    });
    const res = await saveWorksheet(req);
    assert.equal(res.status, 413);
  });

  it("rejects more than MAX_WORKSHEET_QUESTIONS with 400", async () => {
    const req = new Request("http://localhost/api/worksheets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        worksheet: makeValidWorksheet(MAX_WORKSHEET_QUESTIONS + 1),
      }),
    });
    const res = await saveWorksheet(req);
    assert.equal(res.status, 400);
  });

  it("rejects over-long titles with 400", async () => {
    const req = new Request("http://localhost/api/worksheets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: "T".repeat(MAX_WORKSHEET_TITLE_LENGTH + 1),
        worksheet: makeValidWorksheet(1),
      }),
    });
    const res = await saveWorksheet(req);
    assert.equal(res.status, 400);
  });

  it("rejects over-long question string fields with 400", async () => {
    const ws = makeValidWorksheet(1);
    ws.questions[0]!.prompt_latex = "a".repeat(MAX_QUESTION_STRING_LENGTH + 1);
    const req = new Request("http://localhost/api/worksheets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ worksheet: ws }),
    });
    const res = await saveWorksheet(req);
    assert.equal(res.status, 400);
  });

  it("saves valid worksheets and returns worksheet_id", async () => {
    const prevFileFlag = process.env.WORKSHEET_STORE_FILE;
    delete process.env.WORKSHEET_STORE_FILE;
    try {
      const req = new Request("http://localhost/api/worksheets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ worksheet: makeValidWorksheet(2) }),
      });
      const res = await saveWorksheet(req);
      assert.equal(res.status, 200);
      const data = (await res.json()) as { worksheet_id?: string; paid?: boolean };
      assert.ok(data.worksheet_id?.startsWith("ws_"));
      assert.equal(data.paid, false);
    } finally {
      if (prevFileFlag !== undefined) {
        process.env.WORKSHEET_STORE_FILE = prevFileFlag;
      }
    }
  });
});
