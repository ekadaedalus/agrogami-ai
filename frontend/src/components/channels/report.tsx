"use client";

import { CheckIcon, CircleHelpIcon, TriangleAlertIcon } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { formatDay } from "@/components/evidence/format";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { cn } from "@/lib/utils";
import { type Currency, formatMoney, type Report } from "./data";

const PAGE = 20;
const ICONS = { yes: CheckIcon, no: TriangleAlertIcon, unknown: CircleHelpIcon };
const BORDERS = { yes: "border-chart-3", no: "border-destructive", unknown: "border-ember" };
const SIGN = { INFLOW: "+", OUTFLOW: "−", NEUTRAL: "", UNKNOWN: "" } as const;

/** Each message in the time of its own country, with Western digits like the money. */
function formatWhen(value: string, currency: Currency, locale: Locale): string {
  return new Intl.DateTimeFormat(locale === "bn" ? "bn-BD-u-nu-latn" : "en-GB", {
    timeZone: currency === "KES" ? "Africa/Nairobi" : "Asia/Dhaka",
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

/** What was found, what is unclear and whether the numbers add up. */
export function ReportView({ report }: { report: Report }) {
  const t = useTranslations("channels.report");
  const Icon = ICONS[report.adds_up];
  const item = (index: number) => t(report.statement ? "row" : "message", { number: String(index + 1) });
  return (
    <div className="space-y-6" data-verdict={report.adds_up}>
      <div role="status" className={cn("space-y-1 border-l-4 pl-4", BORDERS[report.adds_up])}>
        <p className="flex items-center gap-2 text-xl font-semibold">
          <Icon aria-hidden className="size-5 shrink-0" />
          {t(`verdict.${report.adds_up}`)}
        </p>
        <p className="max-w-prose">{t(`about.${report.adds_up}`)}</p>
      </div>
      {report.problems.length > 0 && (
        <section className="space-y-2">
          <h3 className="font-semibold">{t("problems")}</h3>
          <ul className="max-w-prose list-disc space-y-1 pl-5">
            {report.problems.map(({ code, index }) => (
              <li key={`${code}-${index}`}>{t(`problem.${code}`, { item: index === null ? "" : item(index) })}</li>
            ))}
          </ul>
        </section>
      )}
      <Totals report={report} />
      <section className="space-y-2">
        <h3 className="font-semibold">{t("found")}</h3>
        <Rows report={report} item={item} />
      </section>
    </div>
  );
}

function Totals({ report }: { report: Report }) {
  const t = useTranslations("channels.report");
  const locale = useLocale();
  const { statement, totals } = report;
  if (!statement && totals.length === 0) return null;
  const printed = (value: string | null) =>
    t("printed", { amount: value === null ? t("unknown") : formatMoney(value, "BDT", locale) });
  return (
    <div className="space-y-3">
      {statement ? (
        <>
          {statement.period_start && statement.period_end && (
            <p>{t("period", { start: formatDay(statement.period_start, locale), end: formatDay(statement.period_end, locale) })}</p>
          )}
          <dl className="grid gap-3 sm:grid-cols-2">
            <Total name={t("in")} value={formatMoney(statement.counted_in, "BDT", locale)} note={printed(statement.printed_in)} />
            <Total
              name={t("outWithFees")}
              value={formatMoney(statement.counted_out, "BDT", locale)}
              note={printed(statement.printed_out)}
            />
          </dl>
        </>
      ) : (
        totals.map((total) => (
          <dl key={total.currency} data-currency={total.currency} className="grid gap-3 sm:grid-cols-2">
            <Total name={`${t("in")} (${total.currency})`} value={formatMoney(total.money_in, total.currency, locale)} />
            <Total
              name={`${t("out")} (${total.currency})`}
              value={formatMoney(total.money_out, total.currency, locale)}
              note={total.not_counted > 0 ? t("notCounted", { count: String(total.not_counted) }) : undefined}
            />
          </dl>
        ))
      )}
      <p className="max-w-prose text-sm text-muted-foreground">{t("notIncome")}</p>
    </div>
  );
}

function Total({ name, value, note }: { name: string; value: string; note?: string }) {
  return (
    <div className="rounded-xl border bg-card px-4 py-3">
      <dt className="text-sm text-muted-foreground">{name}</dt>
      <dd className="text-xl font-semibold tabular-nums">{value}</dd>
      {note && <dd className="text-sm text-muted-foreground tabular-nums">{note}</dd>}
    </div>
  );
}

function Rows({ report, item }: { report: Report; item: (index: number) => string }) {
  const t = useTranslations("channels.report");
  const kinds = useTranslations("evidence.kind");
  const locale = useLocale();
  const [shown, setShown] = useState(PAGE);
  const all = [...report.rows, ...report.not_read].sort((a, b) => a.index - b.index);
  if (all.length === 0) return <p>{t("nothing")}</p>;
  return (
    <div className="space-y-3">
      <ul className="divide-y rounded-xl border bg-card">
        {all.slice(0, shown).map((row) =>
          "reason" in row ? (
            <li key={row.index} className="px-4 py-3">
              <p className="font-medium">{item(row.index)}</p>
              <p className="text-muted-foreground">{t(`notRead.${row.reason}`)}</p>
            </li>
          ) : (
            <li key={row.index} className="flex flex-wrap justify-between gap-x-6 gap-y-1 px-4 py-3">
              <div className="min-w-0">
                <p>
                  <span className="font-medium">{row.kind ? kinds(row.kind) : t("unclear.type_unknown")}</span>{" "}
                  <span className="text-sm break-words text-muted-foreground">{row.party}</span>
                </p>
                <p className="text-sm text-muted-foreground">
                  {item(row.index)}
                  {row.time && ` · ${formatWhen(row.time, row.currency, locale)}`}
                </p>
                {row.unclear
                  .filter((code) => code !== "type_unknown" || row.kind !== null)
                  .map((code) => (
                    <p key={code} className="text-sm font-medium">
                      {t(`unclear.${code}`)}
                    </p>
                  ))}
              </div>
              <div className="tabular-nums sm:text-right">
                <p className="font-semibold">
                  {row.amount === null ? t("unknown") : SIGN[row.direction] + formatMoney(row.amount, row.currency, locale)}
                </p>
                {row.fee !== null && (
                  <p className="text-sm text-muted-foreground">{t("fee", { amount: formatMoney(row.fee, row.currency, locale) })}</p>
                )}
                <p className="text-sm text-muted-foreground">
                  {t("balance", { amount: row.balance === null ? t("unknown") : formatMoney(row.balance, row.currency, locale) })}
                </p>
                <p className={cn("text-sm", row.adds_up === false ? "font-medium text-destructive" : "text-muted-foreground")}>
                  {t(row.adds_up === null ? "notCompared" : row.adds_up ? "addsUp" : "breaks")}
                </p>
              </div>
            </li>
          ),
        )}
      </ul>
      {all.length > shown && (
        <Button variant="outline" className="h-11 px-4" onClick={() => setShown(shown + PAGE * 2)}>
          {t("more", { count: String(all.length - shown) })}
        </Button>
      )}
    </div>
  );
}
