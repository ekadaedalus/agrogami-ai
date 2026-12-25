"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { measures } from "@/components/demo/data";
import { api, ApiError } from "@/lib/api";
import { useAccessCode } from "./access";

export const SECTIONS = ["summary", "transactions", "assessment", "reasons"] as const;
export const ITEMS = ["statement_pdf", "more_sms", "daily_balances", "bill_receipts"] as const;
const sections = z.array(z.enum(SECTIONS));
const consentState = z.enum(["active", "revoked", "expired", "replaced"]);

export const applicantsSchema = z.array(z.object({ applicant_id: z.string(), label: z.string().nullable() }));
export const lendersSchema = z.array(z.object({ lender_id: z.string(), name: z.string(), trial: z.boolean() }));

export const consentSchema = z.object({
  consent_id: z.string(),
  lender_id: z.string(),
  lender_name: z.string(),
  lender_trial: z.boolean(),
  sections,
  expires_at: z.string(),
  state: consentState,
});

export const accessesSchema = z.array(
  z.object({
    lender_name: z.string().nullable(),
    actor: z.enum(["lender_key", "field_officer", "branch_manager", "auditor", "agrogami_staff"]),
    channel: z.enum(["api", "prism", "desk"]),
    sections,
    allowed: z.boolean(),
    reason: z.enum(["NO_CONSENT", "REVOKED", "EXPIRED", "OUT_OF_SCOPE", "NOT_SYNTHETIC"]).nullable(),
    created_at: z.string(),
    times: z.number(), // reads with an Agrogami access code are added up per day
  }),
);
export type Accesses = z.infer<typeof accessesSchema>;

export const requestsSchema = z.array(
  z.object({ lender_name: z.string(), items: z.array(z.enum(ITEMS)), text: z.string(), created_at: z.string() }),
);

const summarySchema = z.object({
  records: z.number(),
  records_waiting: z.number(),
  first_record: z.string().nullable(),
  last_record: z.string().nullable(),
  window_days: z.number().nullable(),
  days_covered: z.number().nullable(),
  money_in: z.string().nullable(),
  money_out: z.string().nullable(),
  net: z.string().nullable(),
  totals_complete: z.boolean(),
  lowest_balance: z.string().nullable(),
  checks: z.array(
    z.enum(["RECORDS_WAITING", "NOT_ASSESSED", "DAYS_MISSING", "BALANCES_INCOMPLETE", "BILLS_UNKNOWN", "NEW_RECORDS"]),
  ),
});
export type Summary = z.infer<typeof summarySchema>;

const assessmentSchema = z.object({
  status: z.enum(["READY", "NEEDS_REVIEW", "INSUFFICIENT_EVIDENCE", "ILLUSTRATIVE"]).nullable(),
  as_of: z.string().nullable(),
  score: z.number().nullable(),
});
export type Assessment = z.infer<typeof assessmentSchema>;

export const verificationSchema = z.object({
  status: z.enum(["valid", "expired", "revoked", "changed", "unconfirmed"]),
  changed: z.enum(["signature", "content", "records"]).nullable(),
  issued_at: z.string().nullable(),
  expires_at: z.string().nullable(),
  file_checked: z.boolean(),
});

export const passportSchema = z.object({
  passport_id: z.string(),
  issued_at: z.string(),
  expires_at: z.string(),
  status: verificationSchema.shape.status,
  token: z.string(),
  // Kept exactly as sent: the downloaded file must match the signed text.
  content: z.looseObject({ summary: summarySchema.loose(), assessment: assessmentSchema.loose() }),
});
export type Passport = z.infer<typeof passportSchema>;

export const deskSchema = z.object({
  role: z.enum(["field_officer", "branch_manager", "auditor"]),
  name: z.string(),
  lender_name: z.string(),
  can: z.array(z.enum(["request", "note", "decision"])),
});
export type Desk = z.infer<typeof deskSchema>;

export const casesSchema = z.array(
  z.object({
    applicant_id: z.string(),
    label: z.string().nullable(),
    state: z.enum(["active", "revoked", "expired", "not_shared"]),
    expires_at: z.string().nullable(),
  }),
);

export const entrySchema = z.object({
  entry_id: z.string(),
  kind: z.enum(["request", "note", "decision"]),
  items: z.array(z.enum(ITEMS)),
  text: z.string(),
  author_role: deskSchema.shape.role,
  author_name: z.string(),
  created_at: z.string(),
});
export type Entry = z.infer<typeof entrySchema>;

export const briefSchema = z.object({
  applicant_id: z.string(),
  label: z.string().nullable(),
  expires_at: z.string(),
  sections: z.object({
    summary: summarySchema.optional(),
    assessment: assessmentSchema.optional(),
    reasons: z
      .object({
        reasons: z.array(z.object({ code: z.string(), description: z.string() })),
        window_days: z.number().nullable(),
        measures,
      })
      .optional(),
    transactions: z
      .object({
        events: z.array(
          z.object({
            event_id: z.string(),
            event_timestamp: z.string(),
            transaction_type: z.string(),
            direction: z.enum(["INFLOW", "OUTFLOW", "NEUTRAL", "UNKNOWN"]),
            amount: z.string().nullable(),
          }),
        ),
      })
      .optional(),
  }),
  entries: z.array(entrySchema),
  accesses: accessesSchema.nullable(),
});
export type Brief = z.infer<typeof briefSchema>;

type Path = `/api/v1/lending/${string}`;

export const lendingKey = (code: string | null | undefined, path: Path) => ["lending", code, path];

/** Reads with the stored access code. Nothing is refetched on window focus, because opening a case is logged. */
export function useLending<Schema extends z.ZodType>(path: Path, schema: Schema) {
  const code = useAccessCode();
  return useQuery({
    queryKey: lendingKey(code, path),
    queryFn: ({ signal }) => api(path, schema, { token: code || undefined, signal }),
    refetchOnWindowFocus: false,
    retry: (count, error) => !(error instanceof ApiError) && count < 2,
  });
}

/** Posts with the stored access code, then reloads the listed paths. */
export function useLendingPost<Schema extends z.ZodType>(schema: Schema, reload: Path[] = []) {
  const code = useAccessCode();
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ path, body }: { path: Path; body?: unknown }) =>
      api(path, schema, { method: "POST", body, token: code || undefined }),
    onSuccess: () =>
      Promise.all(reload.map((path) => client.invalidateQueries({ queryKey: lendingKey(code, path), exact: true }))),
  });
}
