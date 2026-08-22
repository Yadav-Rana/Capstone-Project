import { createNeonAuth } from "@neondatabase/auth/next/server";

// Server-side Neon Auth: proxies /api/auth/* to the branch's auth server and
// keeps the session in a FIRST-PARTY signed cookie (no third-party cookies,
// no auth tokens in localStorage). One auth server per Neon branch - the
// base URL must match the branch the backend's APP_ENV selects.
function required(name: string): string {
  const v = process.env[name];
  if (!v) throw new Error(`${name} is not set (see frontend/.env.example)`);
  return v;
}

export const auth = createNeonAuth({
  baseUrl: required("NEON_AUTH_BASE_URL"),
  cookies: { secret: required("NEON_AUTH_COOKIE_SECRET") },
});
