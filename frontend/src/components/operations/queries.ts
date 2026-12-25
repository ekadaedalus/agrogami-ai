import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { useAccessCode } from "@/components/lending/access";
import { api, ApiError } from "@/lib/api";

/** Matches OperationsStatus in src/agrogami/api/routers/operations.py. */
const status = z.object({
  checked_at: z.string(),
  version: z.string(),
  api_started_at: z.string(),
  host: z.object({ in_container: z.boolean(), azure: z.boolean().nullable(), through_cloudflare: z.boolean() }),
  database: z.object({ kind: z.string(), version: z.string(), latency_ms: z.number() }),
  worker: z.object({
    state: z.enum(["not_run", "running", "late"]),
    last_check_at: z.string().nullable(),
    components: z.array(
      z.object({
        component: z.string(),
        healthy: z.boolean(),
        latency_ms: z.number(),
        checked_at: z.string(),
        checks_24h: z.number(),
        failed_24h: z.number(),
      }),
    ),
  }),
  load_test: z.object({
    state: z.enum(["not_run", "unreadable", "available"]),
    result: z
      .object({
        started_at: z.string(),
        duration_seconds: z.number(),
        concurrency: z.number(),
        requests: z.number(),
        errors: z.number(),
        successful_per_second: z.number(),
        p50_ms: z.number().nullable(),
        p95_ms: z.number().nullable(),
        p99_ms: z.number().nullable(),
        paths: z.array(
          z.object({
            path: z.string(),
            requests: z.number(),
            errors: z.number(),
            p50_ms: z.number().nullable(),
            p95_ms: z.number().nullable(),
          }),
        ),
        same_machine: z.boolean(),
        database: z.string().nullable(),
        in_container: z.boolean().nullable(),
        azure: z.boolean().nullable(),
      })
      .nullable(),
  }),
});
export type SystemStatus = z.infer<typeof status>;

const REFRESH_MS = 30_000;

/** The two public addresses need no access code. Any failed answer counts as "not answering". */
export function usePublicCheck(path: "/health" | "/ready") {
  return useQuery({
    queryKey: ["operations", path],
    queryFn: async ({ signal }) => {
      const response = await fetch(path, { signal, cache: "no-store" });
      if (!response.ok) throw new ApiError(response.status);
      return true;
    },
    refetchInterval: REFRESH_MS,
    retry: false,
  });
}

export function useSystemStatus() {
  const code = useAccessCode();
  return useQuery({
    queryKey: ["operations", "status", code],
    queryFn: ({ signal }) => api("/api/v1/operations/status", status, { token: code || undefined, signal }),
    refetchInterval: REFRESH_MS,
    retry: false,
  });
}
