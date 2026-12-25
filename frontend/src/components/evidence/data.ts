"use client";

import { useQuery } from "@tanstack/react-query";
import { createContext, useContext } from "react";
import { z } from "zod";
import { useAccessCode } from "@/components/lending/access";
import { api, ApiError } from "@/lib/api";

/** Matches the contracts in src/agrogami/workbench/. Money stays a decimal string from the server. */
const money = z.string();

const applicantSummary = z.object({
  applicant_id: z.string(),
  key: z.enum(["rahim", "abstention", "patterns", "statement"]).nullable(),
  synthetic: z.boolean(),
  status: z.enum(["scored", "withheld", "not_assessed"]),
  display_score: z.number().nullable(),
  assessed_at: z.string().nullable(),
  record_count: z.number(),
  review_count: z.number(),
});

export const FIGURE_NAMES = [
  "external_inflow_total",
  "external_outflow_total",
  "net_external_cash_flow",
  "observed_minimum_balance",
  "payment_punctuality",
  "active_day_count",
  "coverage_days",
] as const;

const figure = z.object({
  name: z.enum(FIGURE_NAMES),
  unit: z.enum(["taka", "share", "days"]),
  value: money.nullable(),
  complete: z.boolean(),
  event_ids: z.array(z.string()),
});

const applicantOverview = applicantSummary.extend({
  window_days: z.number(),
  model_scope: z.string().nullable(),
  figures: z.array(figure),
});

export const EFFECTS = [
  "money_in",
  "money_out",
  "own_transfer",
  "duplicate",
  "reversed",
  "reversal",
  "review",
  "rejected",
  "not_counted",
] as const;

const ledgerRow = z.object({
  event_id: z.string(),
  time: z.string(),
  kind: z.enum([
    "RECEIPT",
    "SEND_MONEY",
    "CASH_IN",
    "CASH_OUT",
    "PAYMENT",
    "REVERSAL",
    "TRANSFER",
    "CREDIT_SALE",
    "RECEIVABLE",
    "PAYABLE",
    "SETTLEMENT",
    "BALANCE_SNAPSHOT",
    "OTHER",
  ]),
  direction: z.enum(["INFLOW", "OUTFLOW", "NEUTRAL", "UNKNOWN"]),
  amount: money.nullable(),
  fee: money.nullable(),
  balance: money.nullable(),
  party: z.string().nullable(),
  provider: z.string().nullable(),
  effect: z.enum(EFFECTS),
  review_reasons: z.array(z.string()),
  source: z.enum(["sms", "statement", "other"]),
  in_statement: z.boolean(),
});

const statementRow = z.object({
  source_id: z.string(),
  provider: z.string(),
  index: z.number(),
  time: z.string(),
  label: z.string(),
  party: z.string().nullable(),
  money_out: money.nullable(),
  money_in: money.nullable(),
  fee: money.nullable(),
  balance: money,
  reference: z.string().nullable(),
  adds_up: z.boolean().nullable(),
});

export const SMS_FIELDS = [
  "amount",
  "fee",
  "balance",
  "transaction_reference",
  "original_reference",
  "counterparty",
  "event_timestamp",
  "transaction_type",
] as const;

export const numberSource = z.object({
  event: ledgerRow,
  sms: z
    .object({
      status: z.enum(["shown", "missing", "changed"]),
      provider: z.string().nullable(),
      segments: z.array(z.object({ text: z.string(), field: z.enum(SMS_FIELDS).nullable() })),
    })
    .nullable(),
  statement: z.object({
    status: z.enum(["matched", "no_row", "no_statement"]),
    generated: z.boolean(),
    row: statementRow.nullable(),
    comparison: z.array(
      z.object({
        field: z.enum(["amount", "fee", "balance", "time", "direction"]),
        sms: z.string().nullable(),
        statement: z.string().nullable(),
        agrees: z.boolean(),
      }),
    ),
  }),
  changes: z.array(
    z.object({
      fields: z.array(
        z.enum([
          "amount",
          "fee",
          "balance",
          "event_timestamp",
          "direction",
          "ownership",
          "counterparty",
          "due_date",
          "payment_date",
          "reversal_of_event_id",
        ]),
      ),
      reason: z.string(),
      reviewer_alias: z.string(),
      created_at: z.string(),
    }),
  ),
});

const checkId = z.enum(["coverage", "consistency", "arithmetic"]);

const checkReport = z.object({
  withheld: z.boolean(),
  display_score: z.number().nullable(),
  window_days: z.number(),
  model_unavailable: z.boolean(),
  checks: z.array(
    z.object({
      id: checkId,
      passed: z.boolean(),
      problems: z.array(
        z.object({
          code: z.enum([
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
          ]),
          count: z.number(),
          dates: z.array(z.object({ first: z.string(), last: z.string() })),
          event_ids: z.array(z.string()),
        }),
      ),
    }),
  ),
});

const affordability = z.object({
  status: z.enum(["within", "above", "no_surplus", "unavailable"]),
  min_amount: money,
  max_amount: money,
  window_days: z.number(),
  failed_checks: z.array(checkId),
  instalment: money.nullable(),
  limit: money.nullable(),
  room: money.nullable(),
  largest_loan: money.nullable(),
  steps: z.array(
    z.object({
      id: z.enum(["average_month", "weakest_month", "limit", "total", "instalment", "room", "largest_loan"]),
      expression: z.string(),
      value: money,
    }),
  ),
  cash_flow_event_ids: z.array(z.string()),
});

const signalReport = z.object({
  window_days: z.number(),
  rules: z.array(
    z.object({
      id: z.enum(["circular_transfers", "own_money", "sudden_deposit", "balance_chain"]),
      status: z.enum(["found", "not_found", "not_enough_records"]),
      thresholds: z.record(z.string(), z.number()),
      groups: z.array(
        z.object({
          code: z.enum([
            "round_trip",
            "own_receipt",
            "through_another",
            "large_recent_deposit",
            "balance_mismatch",
            "statement_mismatch",
            "statement_arithmetic",
          ]),
          event_ids: z.array(z.string()),
          figures: z.record(z.string(), z.string()),
          statement_rows: z.array(statementRow),
        }),
      ),
    }),
  ),
  income: z.object({
    received: money,
    not_counted: money,
    counted: money,
    in_question: money,
    left: money,
  }),
  events: z.array(ledgerRow),
});

export type ApplicantSummary = z.infer<typeof applicantSummary>;
export type ApplicantOverview = z.infer<typeof applicantOverview>;
export type Figure = z.infer<typeof figure>;
export type LedgerRow = z.infer<typeof ledgerRow>;
export type StatementRow = z.infer<typeof statementRow>;
export type NumberSource = z.infer<typeof numberSource>;
export type SmsField = (typeof SMS_FIELDS)[number];
export type CheckReport = z.infer<typeof checkReport>;
export type Affordability = z.infer<typeof affordability>;
export type SignalReport = z.infer<typeof signalReport>;

type ApiPath = `/api/v1/${string}`;
const PUBLIC_DEMO: ApiPath = "/api/v1/demo";
const BasePath = createContext<ApiPath>("/api/v1/evidence");

/** Wrap these components in it to read the same answers from another router, such as the public demo's. */
export const EvidenceBasePath = BasePath.Provider;

/** Every router needs the access code, except the public demo, which is never sent one. */
function useOrigin() {
  const base = useContext(BasePath);
  const code = useAccessCode();
  return { base, code: base === PUBLIC_DEMO ? null : code };
}

/** Each read is written to the access log, so nothing is read again just because the window got focus or was refused. */
export const quiet = {
  refetchOnWindowFocus: false,
  retry: (count: number, error: Error) => !(error instanceof ApiError) && count < 1,
};

function useEvidence<Schema extends z.ZodType>(path: string, schema: Schema, enabled = true) {
  const { base, code } = useOrigin();
  return useQuery({
    queryKey: ["evidence", base, code, path],
    queryFn: ({ signal }) => api(`${base}${path}` as ApiPath, schema, { token: code || undefined, signal }),
    enabled,
    ...quiet,
  });
}

export const useApplicants = () => useEvidence("/applicants", z.array(applicantSummary));
export const useApplicant = (id: string) => useEvidence(`/applicants/${id}`, applicantOverview);
export const useLedger = (id: string, enabled = true) =>
  useEvidence(`/applicants/${id}/ledger`, z.array(ledgerRow), enabled);
export const useNumberSource = (id: string, eventId: string) =>
  useEvidence(`/applicants/${id}/events/${eventId}/source`, numberSource);
export const useChecks = (id: string) => useEvidence(`/applicants/${id}/checks`, checkReport);
export const useSignals = (id: string) => useEvidence(`/applicants/${id}/signals`, signalReport);

export type LoanTerms = { amount: string; months: string; yearly_charge_percent: string; share_percent: string };

/** Keeps the last answer on screen while the next one is worked out, so dragging does not flicker. */
export function useAffordability(id: string, terms: LoanTerms) {
  const { base, code } = useOrigin();
  const query = new URLSearchParams(terms).toString();
  return useQuery({
    queryKey: ["evidence", base, code, "affordability", id, query],
    queryFn: ({ signal }) =>
      api(`${base}/applicants/${id}/affordability?${query}` as ApiPath, affordability, { token: code || undefined, signal }),
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[4] === id ? previous : undefined,
    ...quiet,
  });
}
