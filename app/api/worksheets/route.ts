import { NextResponse } from "next/server";
import { createWorksheet } from "@/lib/worksheet-store";
import {
  MAX_WORKSHEET_BODY_BYTES,
  readBoundedJsonBody,
  validateSaveWorksheetBody,
} from "@/lib/worksheet-validation";

export async function POST(request: Request) {
  const parsed = await readBoundedJsonBody<unknown>(request, MAX_WORKSHEET_BODY_BYTES);
  if (!parsed.ok) {
    return NextResponse.json({ error: parsed.error }, { status: parsed.status });
  }

  const validated = validateSaveWorksheetBody(parsed.data);
  if (!validated.ok) {
    return NextResponse.json({ error: validated.error }, { status: validated.status });
  }

  const record = await createWorksheet(validated.title, validated.worksheet);

  return NextResponse.json({
    worksheet_id: record.id,
    paid: record.paid,
  });
}
