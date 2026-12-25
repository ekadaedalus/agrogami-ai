"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { quiet } from "@/components/evidence/data";
import { useAccessCode } from "@/components/lending/access";
import { api } from "@/lib/api";

/** Matches the contracts in src/agrogami/chat/. */
const start = z.object({
  applicants: z.array(
    z.object({ applicant_id: z.string(), key: z.enum(["rahim", "abstention", "patterns", "statement"]).nullable() }),
  ),
  ai_ready: z.boolean(),
  questions_per_minute: z.number(),
});

const record = z.object({
  id: z.string(),
  kind: z.enum(["transaction", "assessment", "reason", "factor"]),
  event_id: z.string().nullable(),
  facts: z.array(
    z.object({
      name: z.string(),
      value: z.string(),
      unit: z.enum(["money", "percent", "count", "date", "code", "record"]),
    }),
  ),
});

export const answer = z.object({
  no_ai: z.enum(["no_key", "limit", "down", "unusable", "blocked"]).nullable(),
  outcome: z.enum(["answered", "not_in_records", "decision", "calculation"]).nullable(),
  statements: z.array(z.object({ text: z.string(), citations: z.array(z.string()) })),
  records: z.array(record),
  match_count: z.number(),
  withheld: z
    .object({
      why: z.array(z.enum(["coverage", "bills", "review", "model", "other"])),
      covered_days: z.number().nullable(),
      record_id: z.string(),
    })
    .nullable(),
  left_out: z.number(),
});

export type ChatRecord = z.infer<typeof record>;
export type Answer = z.infer<typeof answer>;

export function useChatStart() {
  const code = useAccessCode();
  return useQuery({
    queryKey: ["chat", code, "start"],
    queryFn: ({ signal }) => api("/api/v1/chat/applicants", start, { token: code || undefined, signal }),
    ...quiet,
  });
}

export function useAsk(applicantId: string) {
  const code = useAccessCode();
  return useMutation({
    mutationFn: (text: string) =>
      api("/api/v1/chat/questions", answer, {
        method: "POST",
        body: { applicant_id: applicantId, text },
        token: code || undefined,
      }),
  });
}
