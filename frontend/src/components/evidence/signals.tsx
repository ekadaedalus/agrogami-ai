"use client";

import { useLocale, useTranslations } from "next-intl";
import { formatTaka } from "@/lib/format";
import { cn } from "@/lib/utils";
import { type SignalReport, useSignals } from "./data";
import { StatementRowView } from "./number-source";
import { QueryState } from "./query-state";
import { RecordList } from "./record-list";

type Rule = SignalReport["rules"][number];
type Group = Rule["groups"][number];
const COUNTS = new Set(["hours", "share", "days_before"]);
const INCOME = ["received", "not_counted", "counted", "in_question", "left"] as const;
const SUBTRACTED = new Set<string>(["not_counted", "in_question"]);

/** Four fixed rules with the records behind each. The wording describes records, never the person. */
export function Signals({ report }: { report: SignalReport }) {
  const t = useTranslations("evidence");
  const found = report.rules.some((rule) => rule.status === "found");
  return (
    <div className="max-w-4xl space-y-8">
      <p className="border-l-4 border-ember pl-4 text-lg">{t("signals.notice")}</p>
      {found && <Income income={report.income} />}
      <ul className="space-y-8">
        {report.rules.map((rule) => (
          <li key={rule.id}>
            <RuleView rule={rule} report={report} />
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Income({ income }: { income: SignalReport["income"] }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  return (
    <section aria-labelledby="signals-income">
      <h2 id="signals-income" className="mb-2 text-xl font-semibold">
        {t("signals.income")}
      </h2>
      <dl className="rounded-xl border bg-card">
        {INCOME.map((name) => (
          <div
            key={name}
            className={cn(
              "flex flex-wrap justify-between gap-x-4 border-b px-4 py-2.5 last:border-b-0",
              SUBTRACTED.has(name) ? "text-muted-foreground" : "font-semibold",
            )}
          >
            <dt>{t(`signals.${name}`)}</dt>
            <dd className="tabular-nums">
              {SUBTRACTED.has(name) && "− "}
              {formatTaka(income[name], locale)}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function RuleView({ rule, report }: { rule: Rule; report: SignalReport }) {
  const t = useTranslations("evidence");
  const { trips = 0, hours = 0, tolerance = 0, share = 0, days = 0, multiple = 0, earlier = 0 } = rule.thresholds;
  const found = rule.status === "found";
  return (
    <section aria-labelledby={`rule-${rule.id}`} className="space-y-4 border-t pt-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2 id={`rule-${rule.id}`} className="text-xl font-semibold">
          {t(`signals.rule.${rule.id}.title`)}
        </h2>
        <span className={cn("rounded-md px-2.5 py-1 font-semibold", found ? "bg-ember/35" : "bg-muted text-muted-foreground")}>
          {t(`signals.status.${rule.status}`)}
        </span>
      </div>
      <p className="text-muted-foreground">
        {t(`signals.rule.${rule.id}.check`, { trips, hours, tolerance, share, days, multiple, earlier })}
      </p>
      {rule.groups.map((group, index) => (
        <GroupView key={index} group={group} report={report} />
      ))}
      {found && (
        <dl className="grid gap-4 sm:grid-cols-2">
          {(["ordinary", "ask"] as const).map((name) => (
            <div key={name}>
              <dt className="font-medium">{t(`signals.${name}`)}</dt>
              <dd className="text-muted-foreground">{t(`signals.rule.${rule.id}.${name}`)}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

export function GroupView({ group, report }: { group: Group; report: SignalReport }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const text = (name: string) => {
    const value = group.figures[name];
    return value === undefined ? t("unknown") : COUNTS.has(name) ? value : formatTaka(value, locale);
  };
  const rows = group.event_ids.flatMap((id) => report.events.filter((event) => event.event_id === id));
  return (
    <div className="space-y-2">
      <p className="font-medium">
        {t(`signals.group.${group.code}`, {
          sent: text("sent"),
          returned: text("returned"),
          hours: text("hours"),
          total: text("total"),
          share: text("share"),
          amount: text("amount"),
          usual: text("usual"),
          days_before: text("days_before"),
          expected: text("expected"),
          reported: text("reported"),
          sms: text("sms"),
          statement: text("statement"),
        })}
      </p>
      {rows.length > 0 && <RecordList rows={rows} />}
      {group.statement_rows.length > 0 && (
        <div className="grid items-start gap-3 sm:grid-cols-2">
          {group.statement_rows.map((row) => (
            <div key={row.index} className="space-y-2">
              <StatementRowView row={row} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function LoadedSignals({ applicantId }: { applicantId: string }) {
  return <QueryState query={useSignals(applicantId)}>{(report) => <Signals report={report} />}</QueryState>;
}
