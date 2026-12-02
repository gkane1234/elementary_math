import assert from "node:assert/strict";
import { beforeEach, describe, it } from "node:test";
import type Stripe from "stripe";
import { processStripeWebhookEvent } from "./stripe-webhook";
import {
  getSubscriptionByUserId,
  resetSubscriptionStoreForTests,
  upsertSubscription,
} from "./subscription-store";

function makeSubscriptionEvent(
  id: string,
  type: "customer.subscription.updated" | "customer.subscription.deleted",
  created: number,
  status: Stripe.Subscription.Status,
  overrides: Partial<Stripe.Subscription> = {},
): Stripe.Event {
  return {
    id,
    object: "event",
    api_version: "2025-01-27.acacia",
    created,
    type,
    livemode: false,
    pending_webhooks: 0,
    request: null,
    data: {
      object: {
        id: "sub_1",
        object: "subscription",
        customer: "cus_1",
        status,
        metadata: { user_id: "user_1" },
        current_period_end: 1800000000,
        ...overrides,
      } as unknown as Stripe.Subscription,
    },
  } as unknown as Stripe.Event;
}

function makeInvoiceEvent(
  id: string,
  type: "invoice.payment_failed" | "invoice.payment_succeeded",
  created: number,
): Stripe.Event {
  return {
    id,
    object: "event",
    api_version: "2025-01-27.acacia",
    created,
    type,
    livemode: false,
    pending_webhooks: 0,
    request: null,
    data: {
      object: {
        id: `in_${id}`,
        object: "invoice",
        customer: "cus_1",
        parent: {
          type: "subscription_details",
          subscription_details: {
            subscription: "sub_1",
          },
        },
      } as unknown as Stripe.Invoice,
    },
  } as unknown as Stripe.Event;
}

describe("processStripeWebhookEvent", () => {
  beforeEach(() => {
    delete process.env.WORKSHEET_STORE_FILE;
    resetSubscriptionStoreForTests();
  });

  it("ignores duplicate event deliveries by event.id", async () => {
    const first = makeSubscriptionEvent(
      "evt_dup_1",
      "customer.subscription.updated",
      100,
      "active",
    );
    const res1 = await processStripeWebhookEvent(first);
    assert.deepEqual(res1, { duplicate: false, handled: true });

    // Even if a later event cancels the subscription, replaying evt_dup_1 must not revert it.
    await processStripeWebhookEvent(
      makeSubscriptionEvent("evt_cancel_2", "customer.subscription.deleted", 200, "canceled"),
    );
    const res2 = await processStripeWebhookEvent(first);
    assert.deepEqual(res2, { duplicate: true, handled: false });

    const sub = await getSubscriptionByUserId("user_1");
    assert.equal(sub?.status, "canceled");
  });

  it("ignores out-of-order older updated event after a newer deleted event", async () => {
    await processStripeWebhookEvent(
      makeSubscriptionEvent("evt_del", "customer.subscription.deleted", 200, "canceled"),
    );
    await processStripeWebhookEvent(
      makeSubscriptionEvent("evt_old_upd", "customer.subscription.updated", 150, "active"),
    );

    const sub = await getSubscriptionByUserId("user_1");
    assert.equal(sub?.status, "canceled");
    assert.equal(sub?.last_event_created, 200);
  });

  it("preserves canceled status if an updated event arrives at the exact same timestamp", async () => {
    await processStripeWebhookEvent(
      makeSubscriptionEvent("evt_del_same", "customer.subscription.deleted", 200, "canceled"),
    );
    await processStripeWebhookEvent(
      makeSubscriptionEvent("evt_upd_same", "customer.subscription.updated", 200, "active"),
    );

    const sub = await getSubscriptionByUserId("user_1");
    assert.equal(sub?.status, "canceled");
  });

  it("transitions past_due on invoice.payment_failed and recovers to active on invoice.payment_succeeded", async () => {
    await upsertSubscription({
      user_id: "user_1",
      stripe_customer_id: "cus_1",
      stripe_subscription_id: "sub_1",
      status: "active",
      event_created: 100,
    });

    await processStripeWebhookEvent(
      makeInvoiceEvent("evt_fail", "invoice.payment_failed", 300),
    );
    assert.equal((await getSubscriptionByUserId("user_1"))?.status, "past_due");

    await processStripeWebhookEvent(
      makeInvoiceEvent("evt_ok", "invoice.payment_succeeded", 360),
    );
    assert.equal((await getSubscriptionByUserId("user_1"))?.status, "active");
  });

  it("ignores an older delayed invoice.payment_failed after a newer invoice.payment_succeeded", async () => {
    await upsertSubscription({
      user_id: "user_1",
      stripe_customer_id: "cus_1",
      stripe_subscription_id: "sub_1",
      status: "active",
      event_created: 100,
    });

    await processStripeWebhookEvent(
      makeInvoiceEvent("evt_ok_first", "invoice.payment_succeeded", 360),
    );
    await processStripeWebhookEvent(
      makeInvoiceEvent("evt_fail_late", "invoice.payment_failed", 300),
    );

    const sub = await getSubscriptionByUserId("user_1");
    assert.equal(sub?.status, "active");
    assert.equal(sub?.last_event_created, 360);
  });
});
