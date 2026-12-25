"use client";

import { useLocale, useTranslations } from "next-intl";
import { QueryState } from "@/components/evidence/query-state";
import { type SeasonReport, useSeasonal } from "./data";
import { Amounts, ApplicantPage, Bar, formatMonth, Records, useMoney } from "./parts";

export function Seasonal({ applicantId, report }: { applicantId: string; report: SeasonReport }) {
  const t = useTranslations("borrower.seasonal");
  const locale = useLocale();
  const money = useMoney();
  if (report.status !== "ready") return <p>{t("notEnough", { needed: report.needed_months, count: report.full_months })}</p>;
  const quiet = report.months.filter((month) => month.season === "quiet");
  const lower = report.months.filter((month) => month.compared === "lower").length;
  const compared = report.months.some((month) => month.compared !== "no_earlier_year");
  return (
    <div className="max-w-3xl space-y-10">
      <section className="space-y-2">
        <p className="text-2xl font-semibold text-balance">
          {!compared ? t("noEarlier") : lower ? t("lower", { count: lower }) : t("asUsual")}
        </p>
        <p className="max-w-prose text-muted-foreground">{t("quiet", { count: quiet.length })}</p>
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("year")}</h2>
        <Amounts
          rows={[
            { label: t("yearIn"), value: money(report.year_in) },
            { label: t("yearOut"), value: money(report.year_out) },
            { label: t("yearLeft"), value: money(report.year_left), strong: true },
            { label: t("average"), value: money(report.average_month) },
            { label: t("short", { count: report.limits.short }), value: money(report.short_average) },
          ]}
        />
        <p className="max-w-prose text-sm text-muted-foreground">{t("shortNote")}</p>
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("months")}</h2>
        <ul className="divide-y rounded-xl border bg-card">
          {report.months.map((month) => (
            <li key={month.month} className="space-y-2 px-4 py-4">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                <h3 className="font-semibold">
                  {formatMonth(month.month, locale)}
                  <span className="font-normal text-muted-foreground"> · {t(`season.${month.season}`)}</span>
                </h3>
                <span className="font-semibold tabular-nums">{money(month.money_in)}</span>
              </div>
              <Bar percent={month.bar_percent} />
              <p className="text-sm">
                {t(`compared.${month.compared}`, { amount: money(month.year_before), percent: month.percent_of_year_before ?? 0 })}
              </p>
              <p className="text-sm text-muted-foreground">{t("out", { amount: money(month.money_out) })}</p>
              <Records applicantId={applicantId} ids={month.event_ids} />
            </li>
          ))}
        </ul>
        <p className="max-w-prose text-sm text-muted-foreground">
          {t("rule", { high: report.limits.high, usual: report.limits.usual })}
        </p>
      </section>
    </div>
  );
}

const LoadedSeasonal = ({ applicantId }: { applicantId: string }) => (
  <QueryState query={useSeasonal(applicantId)}>{(report) => <Seasonal applicantId={applicantId} report={report} />}</QueryState>
);

export const SeasonalContent = () => <ApplicantPage prefer="habib">{(id) => <LoadedSeasonal applicantId={id} />}</ApplicantPage>;
