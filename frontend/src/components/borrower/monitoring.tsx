"use client";

import { useLocale, useTranslations } from "next-intl";
import { formatDay } from "@/components/evidence/format";
import { QueryState } from "@/components/evidence/query-state";
import { cn } from "@/lib/utils";
import { type Monitoring, useMonitoring } from "./data";
import { Amounts, ApplicantPage, Records, useMoney } from "./parts";

type Warning = Monitoring["warnings"][number];
type Instalment = Monitoring["instalments"][number];

export function MonitoringView({ applicantId, report }: { applicantId: string; report: Monitoring }) {
  const t = useTranslations("borrower.monitoring");
  const locale = useLocale();
  const money = useMoney();
  const { loan } = report;
  if (!loan) return <p>{t("noLoan")}</p>;
  const found = report.warnings.filter((warning) => warning.status === "found").length;
  return (
    <div className="max-w-3xl space-y-10">
      <section className="space-y-3">
        <p className="text-2xl font-semibold">{found ? t("found", { count: found }) : t("none")}</p>
        <p className="max-w-prose text-muted-foreground">{t("notice")}</p>
      </section>

      {report.warnings.map((warning) => (
        <WarningView key={warning.id} applicantId={applicantId} warning={warning} />
      ))}

      <section className="space-y-3 border-t pt-5">
        <h2 className="text-xl font-semibold">{t("loan")}</h2>
        <Amounts
          rows={[
            { label: t("amount"), value: money(loan.amount) },
            { label: t("paidOut"), value: formatDay(loan.paid_out_on, locale) },
            { label: t("instalment", { count: loan.count }), value: money(loan.instalment) },
            { label: t("toRepay"), value: money(loan.to_repay) },
            { label: t("repaid"), value: money(loan.repaid) },
          ]}
        />
        <ul className="divide-y rounded-xl border bg-card">
          {report.instalments.map((item) => (
            <InstalmentRow key={item.number} item={item} />
          ))}
        </ul>
      </section>
    </div>
  );
}

function InstalmentRow({ item }: { item: Instalment }) {
  const t = useTranslations("borrower.monitoring");
  const locale = useLocale();
  const attention = item.status === "no_payment_found" || item.status === "unknown";
  return (
    <li className="flex flex-wrap justify-between gap-x-4 px-4 py-2.5">
      <span className="tabular-nums">{t("due", { number: item.number, date: formatDay(item.due, locale) })}</span>
      <span className={attention ? "font-semibold" : "text-muted-foreground"}>
        {t(`state.${item.status}`, {
          date: item.paid_on ? formatDay(item.paid_on, locale) : "",
          days: item.days_late ?? 0,
        })}
      </span>
    </li>
  );
}

function WarningView({ applicantId, warning }: { applicantId: string; warning: Warning }) {
  const t = useTranslations("borrower.monitoring");
  const evidence = useTranslations("evidence");
  const locale = useLocale();
  const money = useMoney();
  const { limits, counts } = warning;
  const found = warning.status === "found";
  const day = (name: string) => (warning.dates[name] ? formatDay(warning.dates[name], locale) : evidence("unknown"));
  return (
    <section aria-labelledby={`warning-${warning.id}`} className="space-y-3 border-t pt-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2 id={`warning-${warning.id}`} className="text-xl font-semibold">
          {t(`rule.${warning.id}.title`)}
        </h2>
        <span className={cn("rounded-md px-2.5 py-1 font-semibold", found ? "bg-ember/35" : "bg-muted text-muted-foreground")}>
          {t(`status.${warning.status}`)}
        </span>
      </div>
      <p className="text-muted-foreground">
        {t(`rule.${warning.id}.check`, {
          days: limits.days ?? 0,
          periods: limits.periods ?? 0,
          fall: limits.fall ?? 0,
          grace: limits.grace ?? 0,
          silent: limits.silent ?? 0,
        })}
      </p>
      {found && (
        <>
          <p className="text-lg font-medium">
            {t(`rule.${warning.id}.found`, {
              recent: money(warning.money.recent),
              usual: money(warning.money.usual),
              instalment: money(warning.money.instalment),
              fall: counts.fall ?? 0,
              number: counts.number ?? 0,
              days: counts.days ?? 0,
              first: day("first"),
              last: day("last"),
              due: day("due"),
            })}
          </p>
          <dl className="grid gap-4 sm:grid-cols-2">
            {(["ordinary", "ask"] as const).map((name) => (
              <div key={name}>
                <dt className="font-medium">{evidence(`signals.${name}`)}</dt>
                <dd className="text-muted-foreground">{t(`rule.${warning.id}.${name}`)}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
      <Records applicantId={applicantId} ids={warning.event_ids} label={t(`rule.${warning.id}.records`)} />
      <Records applicantId={applicantId} ids={warning.compared_ids} label={t("compared")} />
    </section>
  );
}

const LoadedMonitoring = ({ applicantId }: { applicantId: string }) => (
  <QueryState query={useMonitoring(applicantId)}>
    {(report) => <MonitoringView applicantId={applicantId} report={report} />}
  </QueryState>
);

export const MonitoringContent = () => (
  <ApplicantPage prefer="shirin">{(id) => <LoadedMonitoring applicantId={id} />}</ApplicantPage>
);
