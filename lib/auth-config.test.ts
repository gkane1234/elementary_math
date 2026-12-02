import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEV_FALLBACK_AUTH_SECRET,
  isAuthConfigured,
  isProductionAuthEnv,
  resolveAuthSecret,
} from "./auth-config";

describe("resolveAuthSecret", () => {
  it("returns trimmed AUTH_SECRET when set", () => {
    const secret = resolveAuthSecret({
      NODE_ENV: "production",
      AUTH_SECRET: "  super-secret-value  ",
    });
    assert.equal(secret, "super-secret-value");
  });

  it("throws in NODE_ENV=production when AUTH_SECRET is missing or blank", () => {
    assert.throws(
      () => resolveAuthSecret({ NODE_ENV: "production" }),
      /AUTH_SECRET must be set/,
    );
    assert.throws(
      () => resolveAuthSecret({ NODE_ENV: "production", AUTH_SECRET: "   " }),
      /AUTH_SECRET must be set/,
    );
  });

  it("throws at runtime in Vercel production and preview environments when AUTH_SECRET is missing", () => {
    assert.throws(
      () =>
        resolveAuthSecret({
          NODE_ENV: "production",
          VERCEL_ENV: "production",
        }),
      /AUTH_SECRET must be set/,
    );
    assert.throws(
      () =>
        resolveAuthSecret({
          NODE_ENV: "production",
          VERCEL_ENV: "preview",
        }),
      /AUTH_SECRET must be set/,
    );
  });

  it("returns undefined (never fallback) during next build even on Vercel preview/production", () => {
    assert.equal(
      resolveAuthSecret({
        NODE_ENV: "production",
        NEXT_PHASE: "phase-production-build",
      }),
      undefined,
    );
    assert.equal(
      resolveAuthSecret({
        NODE_ENV: "production",
        VERCEL_ENV: "preview",
        NEXT_PHASE: "phase-production-build",
      }),
      undefined,
    );
    assert.equal(
      resolveAuthSecret({
        NODE_ENV: "production",
        VERCEL_ENV: "production",
        NEXT_PHASE: "phase-production-build",
      }),
      undefined,
    );
  });

  it("returns dev fallback only in non-production local environments", () => {
    assert.equal(
      resolveAuthSecret({ NODE_ENV: "development" }),
      DEV_FALLBACK_AUTH_SECRET,
    );
    assert.equal(resolveAuthSecret({ NODE_ENV: "test" }), DEV_FALLBACK_AUTH_SECRET);
  });
});

describe("isProductionAuthEnv & isAuthConfigured", () => {
  it("detects production and preview environments", () => {
    assert.equal(isProductionAuthEnv({ NODE_ENV: "development" }), false);
    assert.equal(isProductionAuthEnv({ NODE_ENV: "production" }), true);
    assert.equal(
      isProductionAuthEnv({ NODE_ENV: "development", VERCEL_ENV: "preview" }),
      true,
    );
  });

  it("requires AUTH_SECRET, AUTH_GOOGLE_ID, and AUTH_GOOGLE_SECRET", () => {
    assert.equal(isAuthConfigured({ NODE_ENV: "development" }), false);
    assert.equal(
      isAuthConfigured({
        NODE_ENV: "development",
        AUTH_SECRET: "abc",
        AUTH_GOOGLE_ID: "id",
        AUTH_GOOGLE_SECRET: "sec",
      }),
      true,
    );
  });
});
