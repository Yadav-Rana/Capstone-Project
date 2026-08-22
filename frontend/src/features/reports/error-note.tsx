"use client";

import { ApiError } from "@/lib/api/client";
import { strings } from "@/lib/strings";

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 0) return strings.errors.offline;
    if (error.status === 401) return strings.errors.signedOut;
    return error.detail || strings.errors.generic;
  }
  return strings.errors.generic;
}

export function ErrorNote({ error }: { error: unknown }) {
  return (
    <p role="alert" className="rounded-2xl bg-bad-100 text-bad-700 px-4 py-3 text-sm font-medium">
      {errorMessage(error)}
    </p>
  );
}
