import { NextResponse } from "next/server";
import { getStripe, getAppOrigin, getPdfPriceCents, isStripeConfigured, stripeKeyError } from "@/lib/stripe";
import { getWorksheet } from "@/lib/worksheet-store";
import {
  MAX_CHECKOUT_BODY_BYTES,
  MAX_WORKSHEET_ID_LENGTH,
  readBoundedJsonBody,
} from "@/lib/worksheet-validation";

type CheckoutBody = {
  worksheet_id?: string;
};

export async function POST(request: Request) {
  if (process.env.STRIPE_PAYMENTS_DISABLED === "true") {
    return NextResponse.json({ error: "Payments are temporarily disabled" }, { status: 503 });
  }

  const keyError = stripeKeyError(process.env.STRIPE_SECRET_KEY);
  if (keyError) {
    return NextResponse.json({ error: keyError }, { status: 503 });
  }

  if (!isStripeConfigured()) {
    return NextResponse.json({ error: "Stripe is not configured" }, { status: 503 });
  }

  const parsed = await readBoundedJsonBody<CheckoutBody>(request, MAX_CHECKOUT_BODY_BYTES);
  if (!parsed.ok) {
    return NextResponse.json({ error: parsed.error }, { status: parsed.status });
  }
  const body = parsed.data;

  const worksheetId = typeof body?.worksheet_id === "string" ? body.worksheet_id.trim() : "";
  if (!worksheetId) {
    return NextResponse.json({ error: "worksheet_id is required" }, { status: 400 });
  }
  if (worksheetId.length > MAX_WORKSHEET_ID_LENGTH) {
    return NextResponse.json(
      { error: `worksheet_id exceeds maximum length of ${MAX_WORKSHEET_ID_LENGTH}` },
      { status: 400 },
    );
  }

  const worksheet = await getWorksheet(worksheetId);
  if (!worksheet) {
    return NextResponse.json({ error: "Worksheet not found" }, { status: 404 });
  }

  if (worksheet.paid) {
    return NextResponse.json({ error: "Worksheet is already paid" }, { status: 409 });
  }

  const origin = getAppOrigin(request);
  const stripe = getStripe();
  const priceCents = getPdfPriceCents();

  const session = await stripe.checkout.sessions.create({
    mode: "payment",
    line_items: [
      {
        quantity: 1,
        price_data: {
          currency: "usd",
          unit_amount: priceCents,
          product_data: {
            name: "Math Worksheet PDF",
            description: worksheet.title,
          },
        },
      },
    ],
    metadata: {
      worksheet_id: worksheetId,
    },
    success_url: `${origin}/success?session_id={CHECKOUT_SESSION_ID}&worksheet_id=${worksheetId}`,
    cancel_url: `${origin}/cancel?worksheet_id=${worksheetId}`,
  });

  if (!session.url) {
    return NextResponse.json({ error: "Failed to create checkout session" }, { status: 500 });
  }

  return NextResponse.json({ url: session.url });
}
