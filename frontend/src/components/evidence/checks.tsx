"use client";

import { CheckIcon, XIcon } from "lucide-react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Button, buttonVariants } from "@/components/ui/button";
import { isBuilt } from "@/lib/features";
import { cn } from "@/lib/utils";
import { type CheckReport, useChecks } from "./data";
import { formatDay } from "./format";
import { QueryState } from "./query-state";
import { RecordsById } from "./record-list";

type Check = CheckReport["checks"][number];
const NEEDS_EVIDENCE = new Set<Check["problems"][number]["code"]>([
  "missing_days",
  "bills_unknown",
  "bill_payment_unknown",
  "no_bills",
  "no_balances",
]);

export function PassOrFail({ passed }: { passed: boolean }) {
  const t = useTranslations("evidence");
  const Icon = passed ? CheckIcon : XIcon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 font-semibold",
        passed ? "bg-chart-3/15 text-foreground" : "bg-destructive text-white",
      )}
    >
      <Icon aria-hidden className="size-4" />
      {t(passed ? "checks.pass" : "checks.fail")}
    </span>
  );
}

/** Coverage, consistency and arithmetic, with what is wrong and what would fix it. */
export function Checks({ applicantId, report }: { applicantId: string; report: CheckReport }) {
  const t = useTranslations("evidence");
  const failed = report.checks.some((check) => !check.passed);
  return (
    <div className="max-w-4xl space-y-6">
      <p className="border-l-4 border-ember pl-4 text-lg font-medium">
        {report.withheld
          ? t(report.model_unavailable ? "checks.modelUnavailable" : "checks.withheld")
          : t(failed ? "checks.scoredWithFailure" : "checks.scored", { score: report.display_score ?? t("unknown") })}
      </p>
      <ul className="divide-y rounded-xl border bg-card">
        {report.checks.map((check) => (
          <li key={check.id} className="space-y-4 px-4 py-5 sm:px-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-xl font-semibold">{t(`checks.name.${check.id}`)}</h2>
                <p className="text-muted-foreground">{t(`checks.question.${check.id}`, { days: report.window_days })}</p>
              </div>
              <PassOrFail passed={check.passed} />
            </div>
            {check.passed && <p>{t(`checks.ok.${check.id}`)}</p>}
            {check.problems.map((problem) => (
              <Problem key={problem.code} applicantId={applicantId} problem={problem} />
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Problem({ applicantId, problem }: { applicantId: string; problem: Check["problems"][number] }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  return (
    <div className="space-y-3 rounded-lg bg-muted px-4 py-3">
      <p className="font-medium">{t(`checks.what.${problem.code}`, { count: problem.count })}</p>
      {problem.dates.length > 0 && (
        <ul className="flex flex-wrap gap-2 text-sm">
          {problem.dates.map(({ first, last }) => (
            <li key={first} className="rounded-md bg-card px-2 py-1 tabular-nums">
              {first === last ? formatDay(first, locale) : `${formatDay(first, locale)} – ${formatDay(last, locale)}`}
            </li>
          ))}
        </ul>
      )}
      <p>
        <span className="font-medium">{t("checks.fix")}: </span>
        {t(`checks.how.${problem.code}`)}
      </p>
      <div className="flex flex-wrap gap-2">
        {NEEDS_EVIDENCE.has(problem.code) && isBuilt("addEvidence") && (
          <Link href="/add-evidence" className={cn(buttonVariants(), "h-11 px-4")}>
            {t("checks.addEvidence")}
          </Link>
        )}
        {problem.event_ids.length > 0 && (
          <Button variant="outline" className="h-11 px-4" aria-expanded={open} onClick={() => setOpen(!open)}>
            {t("checks.records", { count: problem.event_ids.length })}
          </Button>
        )}
      </div>
      {open && <RecordsById applicantId={applicantId} ids={problem.event_ids} />}
    </div>
  );
}

export function LoadedChecks({ applicantId }: { applicantId: string }) {
  return (
    <QueryState query={useChecks(applicantId)}>{(report) => <Checks applicantId={applicantId} report={report} />}</QueryState>
  );
}
