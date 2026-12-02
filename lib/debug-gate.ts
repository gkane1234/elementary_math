/**
 * Controls access to `/api/debug/*` endpoints and the in-app debug panel.
 *
 * `ENABLE_DEBUG_ROUTES=1` is strictly for local debugging and must NEVER be
 * enabled in production deployments.
 */
export function isDebugEnabled(env: NodeJS.ProcessEnv = process.env): boolean {
  if (env.VERCEL_ENV === "production") {
    return false;
  }
  return env.NODE_ENV === "development" || env.ENABLE_DEBUG_ROUTES === "1";
}
