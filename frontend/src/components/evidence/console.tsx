"use client";

import { ArrowLeftIcon, ChevronRightIcon } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Suspense, useId, useState } from "react";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useApplicantName } from "./applicant-page";
import { PassOrFail } from "./checks";
import { type ApplicantOverview, type ApplicantSummary, EFFECTS, useApplicant, useApplicants, useChecks, useLedger, useSignals } from "./data";
import { Figures } from "./figures";
import { formatTime } from "./format";
import { QueryState } from "./query-state";
import { RecordList } from "./record-list";
import { RecordViewer } from "./record-viewer";

const PAGES = [
  ["nextSteps", "/next-steps"],
  ["affordability", "/affordability"],
  ["gaming", "/gaming"],
] as const;

/** The officer's list of applicants, and one applicant's assessment and ledger. */
export function Console() {
  return (
    <Suspense>
      <ConsoleContent />
    </Suspense>
  );
}

function ConsoleContent() {
  const asked = useSearchParams().get("applicant");
  const applicants = useApplicants();
  return (
    <QueryState query={applicants}>
      {(list) => {
        const chosen = list.find((item) => item.applicant_id === asked || item.key === asked);
        return chosen ? <Case key={chosen.applicant_id} applicant={chosen} /> : <ApplicantList list={list} missing={asked !== null} />;
      }}
    </QueryState>
  );
}

export function StatusLabel({ applicant }: { applicant: Pick<ApplicantSummary, "status" | "display_score"> }) {
  const t = useTranslations("evidence");
  return (
    <span className={cn("rounded-md px-2.5 py-1 font-semibold", applicant.status === "scored" ? "bg-chart-3/15" : "bg-ember/25")}>
      {t(`status.${applicant.status}`)}
      {applicant.display_score !== null && ` ${applicant.display_score}`}
    </span>
  );
}

function ApplicantList({ list, missing }: { list: ApplicantSummary[]; missing: boolean }) {
  const t = useTranslations("evidence");
  const name = useApplicantName();
  return (
    <section aria-labelledby="console-list" className="max-w-4xl space-y-4">
      <p>{t("console.intro")}</p>
      {missing && <p role="alert">{t("problem.missing")}</p>}
      <h2 id="console-list" className="text-xl font-semibold">
        {t("console.list")}
      </h2>
      {list.length === 0 && <p>{t("problem.none")}</p>}
      <ul className="divide-y rounded-xl border bg-card">
        {list.map((item) => (
          <li key={item.applicant_id}>
            <Link
              href={`/console?applicant=${item.applicant_id}`}
              className="flex min-h-16 items-center gap-3 px-4 py-3 outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <span className="min-w-0 flex-1">
                <span className="block text-lg font-medium">{name(item)}</span>
                <span className="flex flex-wrap gap-x-4 text-sm text-muted-foreground">
                  {item.synthetic && <span>{t("synthetic")}</span>}
                  <span>{t("records", { count: item.record_count })}</span>
                  {item.review_count > 0 && <span className="font-medium text-foreground">{t("console.review", { count: item.review_count })}</span>}
                </span>
              </span>
              <StatusLabel applicant={item} />
              <ChevronRightIcon aria-hidden className="size-4 shrink-0 text-muted-foreground max-sm:hidden" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Case({ applicant }: { applicant: ApplicantSummary }) {
  const t = useTranslations("evidence");
  const name = useApplicantName();
  const overview = useApplicant(applicant.applicant_id);
  return (
    <RecordViewer applicantId={applicant.applicant_id}>
      <div className="space-y-10">
        <div className="space-y-3">
          <Link href="/console" className="inline-flex min-h-11 items-center gap-2 font-medium underline underline-offset-4">
            <ArrowLeftIcon aria-hidden className="size-4" />
            {t("console.back")}
          </Link>
          <h2 className="text-2xl font-semibold">{name(applicant)}</h2>
          <nav className="flex flex-wrap gap-2">
            {PAGES.map(([id, href]) => (
              <Link
                key={id}
                href={`${href}?applicant=${applicant.applicant_id}`}
                className={cn(buttonVariants({ variant: "outline" }), "h-11 px-4")}
              >
                {t(`console.open.${id}`)}
              </Link>
            ))}
          </nav>
        </div>
        <QueryState query={overview}>{(data) => <Assessment overview={data} />}</QueryState>
        <Ledger applicantId={applicant.applicant_id} />
      </div>
    </RecordViewer>
  );
}

function Assessment({ overview }: { overview: ApplicantOverview }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const checks = useChecks(overview.applicant_id);
  const signals = useSignals(overview.applicant_id);
  return (
    <section aria-labelledby="console-assessment" className="space-y-6">
      <h2 id="console-assessment" className="text-xl font-semibold">
        {t("console.assessment")}
      </h2>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-1">
          {overview.display_score !== null ? (
            <>
              <p>{t("console.score")}</p>
              <p className="text-5xl font-semibold tabular-nums">{overview.display_score}</p>
              <p className="max-w-prose text-sm text-muted-foreground">{t("console.scoreRange")}</p>
            </>
          ) : (
            <>
              <p className="text-2xl font-semibold">{t(`status.${overview.status}`)}</p>
              {overview.status === "withheld" && <p className="text-muted-foreground">{t("checks.withheld")}</p>}
            </>
          )}
          {overview.assessed_at && (
            <p className="text-sm text-muted-foreground">
              {t("console.assessedAt", { time: formatTime(overview.assessed_at, locale) })}
            </p>
          )}
        </div>
        <div className="space-y-3">
          <QueryState query={checks}>
            {(report) => (
              <ul className="divide-y rounded-xl border bg-card">
                {report.checks.map((check) => (
                  <li key={check.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                    {t(`checks.name.${check.id}`)}
                    <PassOrFail passed={check.passed} />
                  </li>
                ))}
              </ul>
            )}
          </QueryState>
          {signals.data && (
            <p>{t("console.patterns", { count: signals.data.rules.filter((rule) => rule.status === "found").length })}</p>
          )}
        </div>
      </div>
      <Figures overview={overview} />
    </section>
  );
}

function Ledger({ applicantId }: { applicantId: string }) {
  const t = useTranslations("evidence");
  const id = useId();
  const ledger = useLedger(applicantId);
  const [effect, setEffect] = useState("all");
  return (
    <section aria-labelledby={`${id}-title`} className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id={`${id}-title`} className="text-xl font-semibold">
          {t("console.ledger")}
        </h2>
        <div className="flex items-center gap-2 max-sm:w-full">
          <label htmlFor={id}>{t("console.filter")}</label>
          <select
            id={id}
            value={effect}
            onChange={(event) => setEffect(event.target.value)}
            className="h-11 min-w-0 rounded-lg border border-input bg-card px-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 max-sm:flex-1"
          >
            <option value="all">{t("console.all")}</option>
            {EFFECTS.map((name) => (
              <option key={name} value={name}>
                {t(`effect.${name}`)}
              </option>
            ))}
          </select>
        </div>
      </div>
      <QueryState query={ledger}>
        {(rows) => {
          const chosen = rows.filter((row) => effect === "all" || row.effect === effect);
          return chosen.length ? <RecordList key={effect} rows={chosen} /> : <p>{t("console.nothing")}</p>;
        }}
      </QueryState>
    </section>
  );
}
