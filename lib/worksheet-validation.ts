import type { WorksheetDraft } from "@/lib/types";

export const MAX_WORKSHEET_BODY_BYTES = 512 * 1024;
export const MAX_WORKSHEET_QUESTIONS = 100;
export const MAX_WORKSHEET_TITLE_LENGTH = 200;
export const MAX_QUESTION_STRING_LENGTH = 8000;
export const MAX_CHECKOUT_BODY_BYTES = 4096;
export const MAX_WORKSHEET_ID_LENGTH = 128;

const QUESTION_STRING_FIELDS = [
  "prompt_latex",
  "prompt_text",
  "answer_latex",
  "type_id",
  "topic",
  "instruction_latex",
  "section_title",
] as const;

export type BoundedJsonResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: 400 | 413; error: string };

/**
 * Reads and parses a JSON request body while enforcing a byte-size ceiling.
 */
export async function readBoundedJsonBody<T>(
  request: Request,
  maxBytes: number,
): Promise<BoundedJsonResult<T>> {
  const headerLength = Number(request.headers.get("content-length"));
  if (Number.isFinite(headerLength) && headerLength > maxBytes) {
    return {
      ok: false,
      status: 413,
      error: `Request body exceeds maximum size of ${maxBytes} bytes`,
    };
  }

  let raw: string;
  try {
    raw = await request.text();
  } catch {
    return { ok: false, status: 400, error: "Invalid request body" };
  }

  if (Buffer.byteLength(raw, "utf8") > maxBytes) {
    return {
      ok: false,
      status: 413,
      error: `Request body exceeds maximum size of ${maxBytes} bytes`,
    };
  }

  try {
    return { ok: true, data: JSON.parse(raw) as T };
  } catch {
    return { ok: false, status: 400, error: "Invalid JSON body" };
  }
}

export type SaveWorksheetPayload = {
  title?: string;
  worksheet?: WorksheetDraft;
};

export type WorksheetValidationResult =
  | { ok: true; title: string; worksheet: WorksheetDraft }
  | { ok: false; status: 400; error: string };

/**
 * Validates structure, question count, and string field lengths for `POST /api/worksheets`.
 */
export function validateSaveWorksheetBody(body: unknown): WorksheetValidationResult {
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return { ok: false, status: 400, error: "Invalid JSON body" };
  }

  const payload = body as SaveWorksheetPayload;
  if (payload.title !== undefined && typeof payload.title !== "string") {
    return { ok: false, status: 400, error: "title must be a string" };
  }
  if (payload.title && payload.title.length > MAX_WORKSHEET_TITLE_LENGTH) {
    return {
      ok: false,
      status: 400,
      error: `title exceeds maximum length of ${MAX_WORKSHEET_TITLE_LENGTH} characters`,
    };
  }

  const ws = payload.worksheet;
  if (!ws || typeof ws !== "object" || Array.isArray(ws)) {
    return { ok: false, status: 400, error: "Worksheet with questions is required" };
  }

  if (ws.title !== undefined && typeof ws.title !== "string") {
    return { ok: false, status: 400, error: "worksheet.title must be a string" };
  }
  if (ws.title && ws.title.length > MAX_WORKSHEET_TITLE_LENGTH) {
    return {
      ok: false,
      status: 400,
      error: `worksheet.title exceeds maximum length of ${MAX_WORKSHEET_TITLE_LENGTH} characters`,
    };
  }

  if (!Array.isArray(ws.questions) || ws.questions.length === 0) {
    return { ok: false, status: 400, error: "Worksheet with questions is required" };
  }

  if (ws.questions.length > MAX_WORKSHEET_QUESTIONS) {
    return {
      ok: false,
      status: 400,
      error: `Worksheet cannot exceed ${MAX_WORKSHEET_QUESTIONS} questions`,
    };
  }

  for (let i = 0; i < ws.questions.length; i++) {
    const q = ws.questions[i] as unknown;
    if (!q || typeof q !== "object" || Array.isArray(q)) {
      return { ok: false, status: 400, error: `Question ${i + 1} is invalid` };
    }
    const rec = q as Record<string, unknown>;
    for (const field of QUESTION_STRING_FIELDS) {
      const val = rec[field];
      if (val !== undefined && val !== null) {
        if (typeof val !== "string") {
          return {
            ok: false,
            status: 400,
            error: `Question ${i + 1} field ${field} must be a string`,
          };
        }
        if (val.length > MAX_QUESTION_STRING_LENGTH) {
          return {
            ok: false,
            status: 400,
            error: `Question ${i + 1} field ${field} exceeds maximum length of ${MAX_QUESTION_STRING_LENGTH} characters`,
          };
        }
      }
    }
  }

  const title = payload.title?.trim() || ws.title?.trim() || "Math Practice";
  return {
    ok: true,
    title,
    worksheet: {
      ...ws,
      title,
    },
  };
}
