import type { z } from "zod";

/** Carries only the HTTP status. The server's response body is never shown or logged. */
export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`Request failed (${status})`);
  }
}

/** Calls FastAPI through this origin and checks the answer against `schema`. `path` starts with /api/v1/. */
export async function api<Schema extends z.ZodType>(
  path: `/api/v1/${string}`,
  schema: Schema,
  options: { method?: "GET" | "POST"; body?: unknown; token?: string; signal?: AbortSignal } = {},
): Promise<z.infer<Schema>> {
  const response = await fetch(path, {
    method: options.method ?? "GET",
    headers: {
      ...(options.body !== undefined && { "Content-Type": "application/json" }),
      ...(options.token && { "X-Agrogami-Token": options.token }),
    },
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  });
  if (!response.ok) throw new ApiError(response.status);
  return schema.parse(await response.json());
}
