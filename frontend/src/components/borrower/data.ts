"use client";

import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { quiet } from "@/components/evidence/data";
import { useAccessCode } from "@/components/lending/access";
import { api } from "@/lib/api";

/** Matches the contracts in src/agrogami/borrower/. Money stays a decimal string from the server. */
export const BASE = "/api/v1/borrower";
const money = z.string();
const ids = z.array(z.string());

const applicant = z.object({
  applicant_id: z.string(),
  key: z.enum(["rahim", "abstention", "patterns", "statement", "habib", "shirin"]).nullable(),
  synthetic: z.boolean(),
});

const PROBLEM_CODES = [
  "not_assessed",
  "reassess_needed",
  "missing_days",
  "bills_unknown",
  "bill_payment_unknown",
  "no_bills",
  "owner_unknown",
  "fact_missing",
  "link_missing",
  "possible_duplicate",
  "statement_disagrees",
  "balance_break",
  "statement_break",
  "amount_implausible",
  "no_balances",
] as const;

const home = z.object({
  as_of: z.string(),
  window_days: z.number(),
  strength: z.enum(["strong", "partial", "weak"]),
  checks: z.array(
    z.object({
      id: z.enum(["coverage", "consistency", "arithmetic"]),
      passed: z.boolean(),
      problems: z.array(
        z.object({
          code: z.enum(PROBLEM_CODES),
          count: z.number(),
          dates: z.array(z.object({ first: z.string(), last: z.string() })),
        }),
      ),
    }),
  ),
  months: z.array(
    z.object({
      month: z.string(),
      complete: z.boolean(),
      so_far: z.boolean(),
      business: money.nullable(),
      abroad: money.nullable(),
      loan: money.nullable(),
      out: money.nullable(),
    }),
  ),
});

const monitoring = z.object({
  as_of: z.string(),
  loan: z
    .object({
      lender: z.string(),
      amount: money,
      instalment: money,
      count: z.number(),
      paid_out_on: z.string(),
      to_repay: money,
      repaid: money,
    })
    .nullable(),
  instalments: z.array(
    z.object({
      number: z.number(),
      due: z.string(),
      status: z.enum(["paid", "paid_late", "no_payment_found", "waiting", "unknown", "upcoming"]),
      paid_on: z.string().nullable(),
      days_late: z.number().nullable(),
      event_ids: ids,
    }),
  ),
  warnings: z.array(
    z.object({
      id: z.enum(["income_falling", "missed_payment", "records_stopped"]),
      status: z.enum(["found", "not_found", "not_enough_records"]),
      limits: z.record(z.string(), z.number()),
      money: z.record(z.string(), money),
      counts: z.record(z.string(), z.number()),
      dates: z.record(z.string(), z.string()),
      event_ids: ids,
      compared_ids: ids,
    }),
  ),
});

const seasonal = z.object({
  as_of: z.string(),
  status: z.enum(["ready", "not_enough_history"]),
  full_months: z.number(),
  needed_months: z.number(),
  limits: z.object({ high: z.number(), usual: z.number(), short: z.number() }),
  months: z.array(
    z.object({
      month: z.string(),
      money_in: money,
      money_out: money,
      bar_percent: z.number(),
      season: z.enum(["harvest", "quiet", "changed"]),
      year_before: money.nullable(),
      percent_of_year_before: z.number().nullable(),
      compared: z.enum(["as_usual", "lower", "no_earlier_year"]),
      event_ids: ids,
    }),
  ),
  year_in: money.nullable(),
  year_out: money.nullable(),
  year_left: money.nullable(),
  average_month: money.nullable(),
  short_average: money.nullable(),
});

const remittances = z.object({
  as_of: z.string(),
  status: z.enum(["found", "none"]),
  limits: z.object({ regular: z.number(), sometimes: z.number(), months: z.number() }),
  regularity: z.enum(["regular", "sometimes", "rare", "unknown"]),
  months_with: z.number(),
  months_counted: z.number(),
  longest_gap: z.number(),
  usual_amount: money.nullable(),
  smallest: money.nullable(),
  largest: money.nullable(),
  received: money.nullable(),
  business: money.nullable(),
  senders: z.array(
    z.object({
      name: z.string(),
      country: z.string(),
      basis: z.enum(["transfer_service", "applicant_said"]),
      transfers: z.number(),
      total: money,
    }),
  ),
  certainty: z.array(
    z.object({
      level: z.enum(["two_sources", "sms_only", "applicant_word", "unclear"]),
      counted: z.boolean(),
      total: money,
      event_ids: ids,
    }),
  ),
  months: z.array(
    z.object({ month: z.string(), complete: z.boolean(), received: money.nullable(), bar_percent: z.number() }),
  ),
});

export type Applicant = z.infer<typeof applicant>;
export type BorrowerHome = z.infer<typeof home>;
export type Monitoring = z.infer<typeof monitoring>;
export type SeasonReport = z.infer<typeof seasonal>;
export type RemittanceReport = z.infer<typeof remittances>;

function useBorrower<Schema extends z.ZodType>(path: `/${string}`, schema: Schema) {
  const code = useAccessCode();
  return useQuery({
    queryKey: ["borrower", code, path],
    queryFn: ({ signal }) => api(`${BASE}${path}`, schema, { token: code || undefined, signal }),
    ...quiet,
  });
}

export const useApplicants = () => useBorrower("/applicants", z.array(applicant));
export const useHome = (id: string) => useBorrower(`/applicants/${id}/home`, home);
export const useMonitoring = (id: string) => useBorrower(`/applicants/${id}/monitoring`, monitoring);
export const useSeasonal = (id: string) => useBorrower(`/applicants/${id}/seasonal`, seasonal);
export const useRemittances = (id: string) => useBorrower(`/applicants/${id}/remittances`, remittances);
