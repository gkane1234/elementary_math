export const DEV_FALLBACK_AUTH_SECRET = "local-dev-only-auth-secret";

/**
 * Returns true when running in a production or preview environment where an
 * explicit `AUTH_SECRET` must be present.
 */
export function isProductionAuthEnv(env: NodeJS.ProcessEnv = process.env): boolean {
  return (
    env.NODE_ENV === "production" ||
    env.VERCEL_ENV === "production" ||
    env.VERCEL_ENV === "preview"
  );
}

/**
 * Resolves the Auth.js signing secret, failing closed in production/preview
 * environments when `AUTH_SECRET` is missing.
 */
export function resolveAuthSecret(env: NodeJS.ProcessEnv = process.env): string | undefined {
  const secret = env.AUTH_SECRET?.trim();
  if (secret) {
    return secret;
  }

  if (isProductionAuthEnv(env)) {
    // Allow local/CI `next build` without secrets while never embedding a fallback secret.
    if (
      env.NEXT_PHASE === "phase-production-build" &&
      env.VERCEL_ENV !== "production" &&
      env.VERCEL_ENV !== "preview"
    ) {
      return undefined;
    }

    throw new Error(
      "AUTH_SECRET must be set in production and preview environments. Generate one with: openssl rand -base64 32",
    );
  }

  return DEV_FALLBACK_AUTH_SECRET;
}

/** Returns true when Auth.js has both a signing secret and Google OAuth credentials. */
export function isAuthConfigured(env: NodeJS.ProcessEnv = process.env): boolean {
  return Boolean(
    env.AUTH_SECRET?.trim() &&
      env.AUTH_GOOGLE_ID?.trim() &&
      env.AUTH_GOOGLE_SECRET?.trim(),
  );
}
