"use client";

import { useQuery } from "@tanstack/react-query";
import { useFormatter, useTranslations } from "next-intl";
import { z } from "zod";
import { api, ApiError } from "@/lib/api";

const Count = z.number().int().nonnegative();
const Response = z.object({
  published: z.boolean(),
  totals: z
    .object({
      generated_at: z.string(),
      people: Count,
      records: Count,
      transactions: Count,
      accepted: Count,
      needs_review: Count,
      rejected: Count,
      records_without_transaction: Count,
    })
    .nullable(),
});

/** The totals exist only on the owner's computer, so the public website does not even ask for them. */
const onThisComputer = () => ["localhost", "127.0.0.1", "[::1]"].includes(window.location.hostname);

/** Without an access code the public server refuses the request, so nothing is published there either. */
const refused = (error: unknown) => error instanceof ApiError && [401, 403].includes(error.status);

export function RealTotals() {
  const t = useTranslations("trust.safeguards");
  const format = useFormatter();
  const { data, error } = useQuery({
    queryKey: ["trust", "real-totals"],
    queryFn: ({ signal }) =>
      onThisComputer()
        ? api("/api/v1/trust/real-totals", Response, { signal })
        : { published: false, totals: null },
    retry: false,
  });
  const totals = data?.published ? data.totals : null;
  const failed = error && !refused(error);
  return (
    <section aria-labelledby="real-totals" className="space-y-3 rounded-lg border bg-card p-5">
      <h2 id="real-totals" className="text-xl font-semibold">{t("panelTitle")}</h2>
      {totals ? (
        <>
          <dl className="divide-y border-y">
            {(
              [
                ["people", totals.people],
                ["records", totals.records],
                ["transactions", totals.transactions],
                ["accepted", totals.accepted],
                ["needsReview", totals.needs_review],
                ["rejected", totals.rejected],
                ["withoutTransaction", totals.records_without_transaction],
              ] as const
            ).map(([label, value]) => (
              <div key={label} className="flex justify-between gap-4 py-2">
                <dt>{t(label)}</dt>
                <dd className="font-medium tabular-nums">{value.toLocaleString("en-IN")}</dd>
              </div>
            ))}
          </dl>
          <p className="text-sm text-muted-foreground">
            {t("counted", { date: format.dateTime(new Date(totals.generated_at), { dateStyle: "long", numberingSystem: "latn" }) })}
          </p>
          <p>{t("ownerOnly")}</p>
        </>
      ) : (
        <>
          <p className="text-lg font-medium">{t(failed ? "unavailable" : "notPublished")}</p>
          <p className="text-muted-foreground">{t(failed ? "unavailableHelp" : "notPublishedHelp")}</p>
        </>
      )}
    </section>
  );
}
