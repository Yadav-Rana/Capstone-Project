import { auth } from "@/lib/auth/server";

// Next.js 16 "proxy" (the former middleware): app screens need a session;
// /auth/* and /api/auth/* stay open.
export default auth.middleware({ loginUrl: "/auth/sign-in" });

export const config = {
  matcher: ["/", "/reports/:path*", "/speak", "/trends", "/profile", "/language", "/consent", "/doctor", "/glossary"],
};
