"use client";

import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { numberSource, quiet } from "@/components/evidence/data";
import { api } from "@/lib/api";

export const DEMO_API = "/api/v1/demo";

/** Matches src/agrogami/demo/stories.py. */
const examples = z.array(z.object({ id: z.enum(["matches", "changed"]), source: numberSource }));

/** What moved the score. The lender desk receives the same list. */
export const measures = z.array(
  z.object({
    name: z.enum([
      "payment_punctuality",
      "net_external_cash_flow",
      "inflow_cv",
      "external_inflow_total",
      "external_outflow_total",
      "active_day_share",
      "median_payment_delay_days",
    ]),
    unit: z.enum(["taka", "share", "days"]),
    value: z.string().nullable(),
    effect: z.enum(["lowers_risk", "raises_risk", "none"]),
    share_percent: z.number(),
  }),
);

const reasons = z.object({ display_score: z.number().nullable(), window_days: z.number(), reasons: measures });
export type Examples = z.infer<typeof examples>;
export type Reasons = z.infer<typeof reasons>;

export const useExamples = () =>
  useQuery({
    queryKey: ["demo", "examples"],
    queryFn: ({ signal }) => api(`${DEMO_API}/examples`, examples, { signal }),
    ...quiet,
  });

export const useReasons = (applicantId: string) =>
  useQuery({
    queryKey: ["demo", "reasons", applicantId],
    queryFn: ({ signal }) => api(`${DEMO_API}/applicants/${applicantId}/reasons`, reasons, { signal }),
    ...quiet,
  });
