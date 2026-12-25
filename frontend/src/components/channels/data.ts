import { z } from "zod";
import type { Locale } from "@/i18n/config";
import { api, ApiError } from "@/lib/api";
import { formatTaka } from "@/lib/format";

export const CHANNELS_API = "/api/v1/channels";
export const MAX_PDF_BYTES = 5 * 1024 * 1024;

/** Matches src/agrogami/channels/reading.py. Money stays a decimal string from the server. */
const currency = z.enum(["BDT", "KES"]);
export type Currency = z.infer<typeof currency>;
const answer = z.enum(["yes", "no", "unknown"]);
const money = z.string().nullable();

export const reportSchema = z.object({
  adds_up: answer,
  rows: z.array(
    z.object({
      index: z.number(),
      currency,
      time: z.string().nullable(),
      kind: z.enum(["RECEIPT", "SEND_MONEY", "CASH_IN", "CASH_OUT", "PAYMENT", "REVERSAL", "TRANSFER"]).nullable(),
      direction: z.enum(["INFLOW", "OUTFLOW", "NEUTRAL", "UNKNOWN"]),
      amount: money,
      fee: money,
      balance: money,
      party: z.string().nullable(),
      reference: z.string().nullable(),
      adds_up: z.boolean().nullable(),
      unclear: z.array(
        z.enum([
          "fee_not_stated",
          "direction_unknown",
          "time_unreadable",
          "repeated",
          "same_reference",
          "type_unknown",
          "amount_unclear",
          "reference_missing",
          "outside_period",
          "out_of_order",
        ]),
      ),
    }),
  ),
  not_read: z.array(z.object({ index: z.number(), reason: z.enum(["unknown_wording", "no_transaction"]) })),
  totals: z.array(
    z.object({
      currency,
      money_in: z.string(),
      money_out: z.string(),
      not_counted: z.number(),
      adds_up: answer,
    }),
  ),
  statement: z
    .object({
      period_start: z.string().nullable(),
      period_end: z.string().nullable(),
      printed_in: money,
      printed_out: money,
      counted_in: z.string(),
      counted_out: z.string(),
    })
    .nullable(),
  problems: z.array(
    z.object({
      code: z.enum([
        "balance_break",
        "total_in_mismatch",
        "total_out_mismatch",
        "row_unreadable",
        "page_unreadable",
        "period_missing",
        "totals_missing",
        "repeated_reference",
        "not_a_statement",
        "row_unclear",
      ]),
      index: z.number().nullable(),
    }),
  ),
});
export type Report = z.infer<typeof reportSchema>;

const sample = z.object({
  id: z.enum(["matches", "changed", "unclear", "two_currencies"]),
  messages: z.array(z.string()),
});
export const samplesSchema = z.array(sample);
export const checkedSamplesSchema = z.array(sample.extend({ report: reportSchema }));

/** Shillings are never turned into taka. Both use exact decimals, each with its own digit grouping. */
export function formatMoney(amount: string, currency: Currency, locale: Locale): string {
  if (currency === "BDT") return formatTaka(amount, locale);
  const formatted = new Intl.NumberFormat("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 20 }).format(
    amount as Intl.StringNumericLiteral,
  );
  return `KSh ${formatted}`;
}

export const checkSms = (text: string, code: string) =>
  api(`${CHANNELS_API}/check/sms`, reportSchema, { method: "POST", body: { text }, token: code || undefined });

/** The server checks the content itself; some browsers leave the type empty. Sent as raw bytes: the server would put a large form upload on disk, and this file must stay in memory. */
export async function checkStatement(file: Blob, code: string): Promise<Report> {
  if (file.size > MAX_PDF_BYTES) throw new ApiError(413);
  const response = await fetch(`${CHANNELS_API}/check/statement`, {
    method: "POST",
    headers: { "Content-Type": file.type || "application/pdf", ...(code && { "X-Agrogami-Token": code }) },
    body: file,
  });
  if (!response.ok) throw new ApiError(response.status);
  return reportSchema.parse(await response.json());
}

export async function sampleStatement(name: "statement" | "statement-changed"): Promise<Blob> {
  const response = await fetch(`${CHANNELS_API}/samples/${name}.pdf`);
  if (!response.ok) throw new ApiError(response.status);
  return response.blob();
}
