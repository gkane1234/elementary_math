import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";
import { isDebugEnabled } from "./debug-gate";
import { GET, PUT } from "../app/api/debug/difficulty-knobs/route";

const origNodeEnv = process.env.NODE_ENV;
const origVercelEnv = process.env.VERCEL_ENV;
const origEnableDebug = process.env.ENABLE_DEBUG_ROUTES;

function restoreEnv() {
  const mutableEnv = process.env as Record<string, string | undefined>;
  if (origNodeEnv === undefined) delete mutableEnv.NODE_ENV;
  else mutableEnv.NODE_ENV = origNodeEnv;

  if (origVercelEnv === undefined) delete mutableEnv.VERCEL_ENV;
  else mutableEnv.VERCEL_ENV = origVercelEnv;

  if (origEnableDebug === undefined) delete mutableEnv.ENABLE_DEBUG_ROUTES;
  else mutableEnv.ENABLE_DEBUG_ROUTES = origEnableDebug;
}

describe("isDebugEnabled", () => {
  it("is enabled only in development or with explicit ENABLE_DEBUG_ROUTES=1 outside Vercel production", () => {
    assert.equal(isDebugEnabled({ NODE_ENV: "development" }), true);
    assert.equal(isDebugEnabled({ NODE_ENV: "production" }), false);
    assert.equal(isDebugEnabled({ NODE_ENV: "test" }), false);
    assert.equal(
      isDebugEnabled({ NODE_ENV: "test", ENABLE_DEBUG_ROUTES: "1" }),
      true,
    );
    assert.equal(
      isDebugEnabled({
        NODE_ENV: "development",
        VERCEL_ENV: "production",
        ENABLE_DEBUG_ROUTES: "1",
      }),
      false,
    );
  });
});

describe("/api/debug/difficulty-knobs", () => {
  afterEach(() => {
    restoreEnv();
  });

  it("returns 404 for GET and PUT in production mode", async () => {
    const mutableEnv = process.env as Record<string, string | undefined>;
    mutableEnv.NODE_ENV = "production";
    delete mutableEnv.ENABLE_DEBUG_ROUTES;
    delete mutableEnv.VERCEL_ENV;

    const getRes = await GET();
    assert.equal(getRes.status, 404);

    const putRes = await PUT(
      new Request("http://localhost/api/debug/difficulty-knobs", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ updates: { "foo.bar": 1 } }),
      }),
    );
    assert.equal(putRes.status, 404);
  });

  it("allows GET in development mode", async () => {
    const mutableEnv = process.env as Record<string, string | undefined>;
    mutableEnv.NODE_ENV = "development";
    delete mutableEnv.VERCEL_ENV;

    const getRes = await GET();
    assert.equal(getRes.status, 200);
    const data = (await getRes.json()) as { path?: string; knobs?: unknown };
    assert.ok(data.path?.includes("difficulty_knobs.json"));
    assert.ok(data.knobs && typeof data.knobs === "object");
  });
});
