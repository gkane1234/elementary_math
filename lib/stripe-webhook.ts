import type Stripe from "stripe";
import { getStripe } from "@/lib/stripe";
import {
  getSubscriptionByCustomerId,
  hasProcessedWebhookEvent,
  markWebhookEventProcessed,
  updateSubscriptionByCustomerId,
  upsertSubscription,
} from "@/lib/subscription-store";
import { markWorksheetPaid } from "@/lib/worksheet-store";

export type WebhookProcessResult = {
  duplicate: boolean;
  handled: boolean;
};

export type WebhookDeps = {
  retrieveSubscription?: (subscriptionId: string) => Promise<Stripe.Subscription>;
};

function periodEndIso(subscription: Stripe.Subscription): string | null {
  const periodEnd = (subscription as Stripe.Subscription & { current_period_end?: number })
    .current_period_end;
  if (typeof periodEnd !== "number") {
    return null;
  }
  return new Date(periodEnd * 1000).toISOString();
}

function extractCustomerId(
  customer: string | Stripe.Customer | Stripe.DeletedCustomer | null | undefined,
): string | null {
  if (!customer) return null;
  return typeof customer === "string" ? customer : customer.id;
}

function extractInvoiceSubscriptionId(invoice: Stripe.Invoice): string | undefined {
  const legacy = (invoice as Stripe.Invoice & { subscription?: string | { id: string } | null })
    .subscription;
  if (typeof legacy === "string") return legacy;
  if (legacy && typeof legacy === "object" && "id" in legacy) return legacy.id;

  const sub = invoice.parent?.subscription_details?.subscription;
  if (typeof sub === "string") return sub;
  if (sub && typeof sub === "object" && "id" in sub) return sub.id;
  return undefined;
}

async function syncSubscriptionFromStripe(
  subscription: Stripe.Subscription,
  eventCreated: number,
): Promise<void> {
  const customerId = extractCustomerId(subscription.customer);
  if (!customerId) return;

  const userId = subscription.metadata?.user_id;
  const existing = await getSubscriptionByCustomerId(customerId);

  if (userId) {
    await upsertSubscription({
      user_id: userId,
      email: existing?.email ?? null,
      stripe_customer_id: customerId,
      stripe_subscription_id: subscription.id,
      status: subscription.status,
      current_period_end: periodEndIso(subscription),
      event_created: eventCreated,
    });
    return;
  }

  if (existing) {
    await updateSubscriptionByCustomerId(customerId, {
      status: subscription.status,
      stripe_subscription_id: subscription.id,
      current_period_end: periodEndIso(subscription),
      event_created: eventCreated,
    });
  }
}

/**
 * Processes a verified Stripe webhook event idempotently and enforces
 * `event.created` ordering so delayed/replayed events cannot regress state.
 */
export async function processStripeWebhookEvent(
  event: Stripe.Event,
  deps: WebhookDeps = {},
): Promise<WebhookProcessResult> {
  if (await hasProcessedWebhookEvent(event.id)) {
    return { duplicate: true, handled: false };
  }

  const retrieveSubscription =
    deps.retrieveSubscription ??
    ((id: string) => getStripe().subscriptions.retrieve(id));

  let handled = false;

  if (event.type === "checkout.session.completed") {
    const session = event.data.object as Stripe.Checkout.Session;

    if (session.mode === "payment") {
      const worksheetId = session.metadata?.worksheet_id;
      if (worksheetId && session.payment_status === "paid") {
        await markWorksheetPaid(worksheetId, session.id, session.customer_details?.email);
      }
      handled = true;
    }

    if (session.mode === "subscription") {
      const userId = session.metadata?.user_id ?? session.client_reference_id;
      const customerId = extractCustomerId(session.customer);
      const subscriptionId =
        typeof session.subscription === "string"
          ? session.subscription
          : session.subscription?.id;

      if (userId && customerId && subscriptionId) {
        const subscription = await retrieveSubscription(subscriptionId);
        await upsertSubscription({
          user_id: userId,
          email: session.customer_details?.email ?? session.customer_email ?? null,
          stripe_customer_id: customerId,
          stripe_subscription_id: subscription.id,
          status: subscription.status,
          current_period_end: periodEndIso(subscription),
          event_created: event.created,
        });
      }
      handled = true;
    }
  } else if (
    event.type === "customer.subscription.updated" ||
    event.type === "customer.subscription.deleted"
  ) {
    const subscription = event.data.object as Stripe.Subscription;
    await syncSubscriptionFromStripe(subscription, event.created);
    handled = true;
  } else if (event.type === "invoice.payment_failed") {
    const invoice = event.data.object as Stripe.Invoice;
    const customerId = extractCustomerId(invoice.customer);
    const subscriptionId = extractInvoiceSubscriptionId(invoice);
    if (customerId && subscriptionId) {
      await updateSubscriptionByCustomerId(customerId, {
        status: "past_due",
        stripe_subscription_id: subscriptionId,
        event_created: event.created,
      });
    }
    handled = true;
  } else if (event.type === "invoice.payment_succeeded") {
    const invoice = event.data.object as Stripe.Invoice;
    const customerId = extractCustomerId(invoice.customer);
    const subscriptionId = extractInvoiceSubscriptionId(invoice);
    if (customerId && subscriptionId) {
      await updateSubscriptionByCustomerId(customerId, {
        status: "active",
        stripe_subscription_id: subscriptionId,
        event_created: event.created,
      });
    }
    handled = true;
  }

  await markWebhookEventProcessed(event.id);
  return { duplicate: false, handled };
}
