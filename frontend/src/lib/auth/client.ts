"use client";

import { createAuthClient } from "@neondatabase/auth/next";

// Browser client talking to our own /api/auth/* (same origin). Ships the
// Better Auth jwt plugin, so authClient.token() returns the 15-minute EdDSA
// JWT the FastAPI backend verifies (backend/app/auth.py).
export const authClient = createAuthClient();
