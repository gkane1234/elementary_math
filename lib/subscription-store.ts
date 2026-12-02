import { promises as fs } from "fs";
import path from "path";

export type SubscriptionStatus =
  | "active"
  | "trialing"
  | "past_due"
  | "canceled"
  | "unpaid"
  | "incomplete"
  | "incomplete_expired"
  | "paused"
  | string;

export type StoredSubscription = {
  user_id: string;
  email: string | null;
  stripe_customer_id: string;
  stripe_subscription_id: string;
  status: SubscriptionStatus;
  current_period_end: string | null;
  last_event_created?: number | null;
  updated_at: string;
};

const DATA_DIR = path.join(process.cwd(), ".data");
const DATA_FILE = path.join(DATA_DIR, "subscriptions.json");
const MAX_PROCESSED_EVENTS = 10_000;

declare global {
  // eslint-disable-next-line no-var
  var __subscriptionStore: Map<string, StoredSubscription> | undefined;
  // eslint-disable-next-line no-var
  var __subscriptionByCustomer: Map<string, string> | undefined;
  // eslint-disable-next-line no-var
  var __processedStripeEvents: Set<string> | undefined;
}

function getMemoryStore(): Map<string, StoredSubscription> {
  if (!global.__subscriptionStore) {
    global.__subscriptionStore = new Map();
  }
  return global.__subscriptionStore;
}

function getCustomerIndex(): Map<string, string> {
  if (!global.__subscriptionByCustomer) {
    global.__subscriptionByCustomer = new Map();
  }
  return global.__subscriptionByCustomer;
}

function getProcessedEventsSet(): Set<string> {
  if (!global.__processedStripeEvents) {
    global.__processedStripeEvents = new Set();
  }
  return global.__processedStripeEvents;
}

function useFileStore(): boolean {
  return process.env.NODE_ENV === "development" || process.env.WORKSHEET_STORE_FILE === "true";
}

type FileStoreShape = {
  byUserId: Record<string, StoredSubscription>;
  byCustomerId: Record<string, string>;
  processedEventIds?: string[];
};

async function readFileStore(): Promise<FileStoreShape> {
  try {
    const raw = await fs.readFile(DATA_FILE, "utf-8");
    const parsed = JSON.parse(raw) as FileStoreShape;
    return {
      byUserId: parsed.byUserId ?? {},
      byCustomerId: parsed.byCustomerId ?? {},
      processedEventIds: Array.isArray(parsed.processedEventIds)
        ? parsed.processedEventIds
        : [],
    };
  } catch {
    return { byUserId: {}, byCustomerId: {}, processedEventIds: [] };
  }
}

async function writeFileStore(data: FileStoreShape): Promise<void> {
  await fs.mkdir(DATA_DIR, { recursive: true });
  await fs.writeFile(DATA_FILE, JSON.stringify(data, null, 2), "utf-8");
}

function shouldIgnoreStaleEvent(
  existing: StoredSubscription | null | undefined,
  eventCreated: number | null | undefined,
  incomingSubscriptionId: string,
  incomingStatus: SubscriptionStatus,
): boolean {
  if (!existing || eventCreated == null || existing.last_event_created == null) {
    return false;
  }
  if (eventCreated < existing.last_event_created) {
    return true;
  }
  if (
    eventCreated === existing.last_event_created &&
    existing.stripe_subscription_id === incomingSubscriptionId &&
    existing.status === "canceled" &&
    incomingStatus !== "canceled"
  ) {
    return true;
  }
  return false;
}

export function resetSubscriptionStoreForTests(): void {
  getMemoryStore().clear();
  getCustomerIndex().clear();
  getProcessedEventsSet().clear();
}

export async function hasProcessedWebhookEvent(eventId: string): Promise<boolean> {
  if (!eventId) return false;
  if (useFileStore()) {
    const store = await readFileStore();
    return (store.processedEventIds ?? []).includes(eventId);
  }
  return getProcessedEventsSet().has(eventId);
}

export async function markWebhookEventProcessed(eventId: string): Promise<void> {
  if (!eventId) return;
  if (useFileStore()) {
    const store = await readFileStore();
    const list = store.processedEventIds ?? [];
    if (!list.includes(eventId)) {
      list.push(eventId);
      if (list.length > MAX_PROCESSED_EVENTS) {
        list.splice(0, list.length - MAX_PROCESSED_EVENTS);
      }
      store.processedEventIds = list;
      await writeFileStore(store);
    }
    return;
  }

  const set = getProcessedEventsSet();
  set.add(eventId);
  if (set.size > MAX_PROCESSED_EVENTS) {
    const oldest = set.values().next().value;
    if (oldest !== undefined) {
      set.delete(oldest);
    }
  }
}

export function isEntitled(status: SubscriptionStatus | null | undefined): boolean {
  return status === "active" || status === "trialing";
}

export async function getSubscriptionByUserId(
  userId: string,
): Promise<StoredSubscription | null> {
  if (useFileStore()) {
    const store = await readFileStore();
    return store.byUserId[userId] ?? null;
  }

  return getMemoryStore().get(userId) ?? null;
}

export async function getSubscriptionByCustomerId(
  customerId: string,
): Promise<StoredSubscription | null> {
  if (useFileStore()) {
    const store = await readFileStore();
    const userId = store.byCustomerId[customerId];
    if (!userId) {
      return null;
    }
    return store.byUserId[userId] ?? null;
  }

  const userId = getCustomerIndex().get(customerId);
  if (!userId) {
    return null;
  }
  return getMemoryStore().get(userId) ?? null;
}

export async function upsertSubscription(input: {
  user_id: string;
  email?: string | null;
  stripe_customer_id: string;
  stripe_subscription_id: string;
  status: SubscriptionStatus;
  current_period_end?: string | null;
  event_created?: number | null;
}): Promise<StoredSubscription> {
  const existing = await getSubscriptionByUserId(input.user_id);
  if (
    shouldIgnoreStaleEvent(
      existing,
      input.event_created,
      input.stripe_subscription_id,
      input.status,
    )
  ) {
    return existing!;
  }

  const nextEventCreated =
    input.event_created != null && existing?.last_event_created != null
      ? Math.max(input.event_created, existing.last_event_created)
      : (input.event_created ?? existing?.last_event_created ?? null);

  const record: StoredSubscription = {
    user_id: input.user_id,
    email: input.email !== undefined ? input.email : (existing?.email ?? null),
    stripe_customer_id: input.stripe_customer_id,
    stripe_subscription_id: input.stripe_subscription_id,
    status: input.status,
    current_period_end:
      input.current_period_end !== undefined
        ? input.current_period_end
        : (existing?.current_period_end ?? null),
    last_event_created: nextEventCreated,
    updated_at: new Date().toISOString(),
  };

  if (useFileStore()) {
    const store = await readFileStore();
    store.byUserId[record.user_id] = record;
    store.byCustomerId[record.stripe_customer_id] = record.user_id;
    await writeFileStore(store);
    return record;
  }

  getMemoryStore().set(record.user_id, record);
  getCustomerIndex().set(record.stripe_customer_id, record.user_id);
  return record;
}

export async function updateSubscriptionByCustomerId(
  customerId: string,
  patch: {
    status?: SubscriptionStatus;
    stripe_subscription_id?: string;
    current_period_end?: string | null;
    email?: string | null;
    event_created?: number | null;
  },
): Promise<StoredSubscription | null> {
  const existing = await getSubscriptionByCustomerId(customerId);
  if (!existing) {
    return null;
  }

  const nextSubId = patch.stripe_subscription_id ?? existing.stripe_subscription_id;
  const nextStatus = patch.status ?? existing.status;
  if (shouldIgnoreStaleEvent(existing, patch.event_created, nextSubId, nextStatus)) {
    return existing;
  }

  return upsertSubscription({
    user_id: existing.user_id,
    email: patch.email !== undefined ? patch.email : existing.email,
    stripe_customer_id: existing.stripe_customer_id,
    stripe_subscription_id: nextSubId,
    status: nextStatus,
    current_period_end:
      patch.current_period_end !== undefined
        ? patch.current_period_end
        : existing.current_period_end,
    event_created: patch.event_created,
  });
}
