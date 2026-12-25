"use client";

import { useLocale, useTranslations } from "next-intl";
import { QueryState } from "@/components/evidence/query-state";
import type { Locale } from "@/i18n/config";
import { type RemittanceReport, useRemittances } from "./data";
import { Amounts, ApplicantPage, Bar, formatMonth, Records, useMoney } from "./parts";

const country = (code: string, locale: Locale) => new Intl.DisplayNames([locale], { type: "region" }).of(code) ?? code;

export function Remittances({ applicantId, report }: { applicantId: string; report: RemittanceReport }) {
  const t = useTranslations("borrower.remittances");
  const locale = useLocale();
  const money = useMoney();
  if (report.status === "none") return <p>{t("none")}</p>;
  return (
    <div className="max-w-3xl space-y-10">
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("howRegular")}</h2>
        <p className="text-2xl font-semibold">{t(`regularity.${report.regularity}`)}</p>
        <p>{t("regularFacts", { with: report.months_with, months: report.months_counted, gap: report.longest_gap })}</p>
        <Amounts
          rows={[
            { label: t("usual"), value: money(report.usual_amount), strong: true },
            { label: t("range"), value: `${money(report.smallest)} – ${money(report.largest)}` },
          ]}
        />
        <ul className="divide-y rounded-xl border bg-card">
          {report.months.map((month) => (
            <li key={month.month} className="space-y-1.5 px-4 py-2.5">
              <div className="flex flex-wrap justify-between gap-x-4">
                <span>{formatMonth(month.month, locale)}</span>
                <span className="font-semibold tabular-nums">
                  {month.received !== null && Number(month.received) === 0 ? t("noTransfer") : money(month.received)}
                </span>
              </div>
              <Bar percent={month.bar_percent} />
            </li>
          ))}
        </ul>
        <p className="max-w-prose text-sm text-muted-foreground">
          {t("rule", { regular: report.limits.regular, sometimes: report.limits.sometimes, months: report.limits.months })}
        </p>
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("fromWhere")}</h2>
        <ul className="divide-y rounded-xl border bg-card">
          {report.senders.map((sender) => (
            <li key={sender.name} className="space-y-1 px-4 py-3">
              <div className="flex flex-wrap justify-between gap-x-4">
                <span className="font-semibold">{country(sender.country, locale)}</span>
                <span className="tabular-nums">{t("transfers", { count: sender.transfers, total: money(sender.total) })}</span>
              </div>
              <p className="text-sm">{t(`basis.${sender.basis}`)}</p>
              <p className="text-sm break-all text-muted-foreground">{sender.name}</p>
            </li>
          ))}
        </ul>
        <p className="max-w-prose text-sm text-muted-foreground">{t("countryNote")}</p>
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("howSure")}</h2>
        <ul className="divide-y rounded-xl border bg-card">
          {report.certainty.map((group) => (
            <li key={group.level} className="space-y-2 px-4 py-4">
              <div className="flex flex-wrap justify-between gap-x-4">
                <h3 className="font-semibold">{t(`level.${group.level}`)}</h3>
                <span className="font-semibold tabular-nums">{money(group.total)}</span>
              </div>
              <p>{t(`levelWhy.${group.level}`)}</p>
              <p className="text-sm text-muted-foreground">{t(group.counted ? "counted" : "notCounted")}</p>
              <Records applicantId={applicantId} ids={group.event_ids} />
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("separate")}</h2>
        <Amounts
          rows={[
            { label: t("received"), value: money(report.received) },
            { label: t("business"), value: money(report.business) },
          ]}
        />
        <p className="max-w-prose text-sm text-muted-foreground">{t("separateNote")}</p>
      </section>
    </div>
  );
}

const LoadedRemittances = ({ applicantId }: { applicantId: string }) => (
  <QueryState query={useRemittances(applicantId)}>
    {(report) => <Remittances applicantId={applicantId} report={report} />}
  </QueryState>
);

export const RemittancesContent = () => (
  <ApplicantPage prefer="habib">{(id) => <LoadedRemittances applicantId={id} />}</ApplicantPage>
);
