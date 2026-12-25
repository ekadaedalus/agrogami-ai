"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { LoadedChecks, PassOrFail } from "@/components/evidence/checks";
import { type CheckReport, type SignalReport, useChecks, useLedger, useNumberSource, useSignals } from "@/components/evidence/data";
import { formatDay } from "@/components/evidence/format";
import { LoadedFigures } from "@/components/evidence/figures";
import { Loan } from "@/components/evidence/loan";
import { NumberSourceView } from "@/components/evidence/number-source";
import { QueryState } from "@/components/evidence/query-state";
import { RecordList } from "@/components/evidence/record-list";
import { GroupView, Income, RuleView } from "@/components/evidence/signals";
import { cn } from "@/lib/utils";
import { LoadedReasons } from "./reasons";

type StepProps = { applicantId: string };
type Group = SignalReport["rules"][number]["groups"][number];

/** Four made-up applicants, three taps each. Every step shows an answer the server worked out. */
export const STORIES = {
  scored: {
    applicant: "rahim",
    steps: [
      ["reasons", LoadedReasons],
      ["sources", LoadedFigures],
      ["loan", Loan],
    ],
  },
  withheld: {
    applicant: "abstention",
    steps: [
      ["record", Records],
      ["missing", Missing],
      ["fix", Fixes],
    ],
  },
  patterns: {
    applicant: "patterns",
    steps: [
      ["rules", Rules],
      ["edited", DisagreeingMessage],
      ["result", LoadedChecks],
    ],
  },
  altered: {
    applicant: "statement",
    steps: [
      ["row", BrokenRow],
      ["message", DisagreeingMessage],
      ["result", LoadedChecks],
    ],
  },
} as const;
export type StoryId = keyof typeof STORIES;
export const STORY_IDS = Object.keys(STORIES) as StoryId[];

function Records({ applicantId }: StepProps) {
  return <QueryState query={useLedger(applicantId)}>{(rows) => <RecordList rows={rows} />}</QueryState>;
}

const failing = (report: CheckReport) => report.checks.filter((check) => !check.passed);

function Missing({ applicantId }: StepProps) {
  const t = useTranslations("evidence.checks");
  return (
    <QueryState query={useChecks(applicantId)}>
      {(report) => (
        <ul className="divide-y rounded-xl border bg-card">
          {report.checks.map((check) => (
            <li key={check.id} className="space-y-2 px-4 py-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h3 className="text-lg font-semibold">{t(`name.${check.id}`)}</h3>
                <PassOrFail passed={check.passed} />
              </div>
              {check.passed ? (
                <p>{t(`ok.${check.id}`)}</p>
              ) : (
                check.problems.map((problem) => <p key={problem.code}>{t(`what.${problem.code}`, { count: problem.count })}</p>)
              )}
            </li>
          ))}
        </ul>
      )}
    </QueryState>
  );
}

function Fixes({ applicantId }: StepProps) {
  const t = useTranslations("evidence.checks");
  const demo = useTranslations("demo");
  const locale = useLocale();
  return (
    <QueryState query={useChecks(applicantId)}>
      {(report) => (
        <div className="space-y-5">
          <ol className="list-decimal space-y-3 pl-6 text-lg">
            {failing(report).flatMap((check) =>
              check.problems.map((problem) => (
                <li key={problem.code}>
                  {t(`how.${problem.code}`)}
                  {problem.dates.map(({ first, last }) => (
                    <span key={first} className="block text-base text-muted-foreground tabular-nums">
                      {formatDay(first, locale)} – {formatDay(last, locale)}
                    </span>
                  ))}
                </li>
              )),
            )}
          </ol>
          <p className="border-l-4 border-ember pl-4">{demo("notLow")}</p>
        </div>
      )}
    </QueryState>
  );
}

function Rules({ applicantId }: StepProps) {
  const t = useTranslations("evidence.signals");
  const demo = useTranslations("demo");
  const [chosen, setChosen] = useState<SignalReport["rules"][number]["id"]>("circular_transfers");
  return (
    <QueryState query={useSignals(applicantId)}>
      {(report) => {
        const rule = report.rules.find((item) => item.id === chosen);
        return (
          <div className="space-y-6">
            <Income income={report.income} />
            <div role="group" aria-label={demo("chooseRule")} className="grid gap-2 sm:grid-cols-2">
              {report.rules.map(({ id }) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={id === chosen}
                  onClick={() => setChosen(id)}
                  className={cn(
                    "min-h-12 rounded-lg border bg-card px-4 py-2 text-left font-medium outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50",
                    id === chosen && "border-primary bg-accent",
                  )}
                >
                  {t(`rule.${id}.title`)}
                </button>
              ))}
            </div>
            {rule && <RuleView rule={rule} report={report} />}
            <p className="border-l-4 border-ember pl-4">{t("notice")}</p>
          </div>
        );
      }}
    </QueryState>
  );
}

/** Hands the first group of one kind to `children`. The server found it; nothing is picked by hand. */
function Found({
  applicantId,
  code,
  children,
}: StepProps & { code: Group["code"]; children: (group: Group, report: SignalReport) => React.ReactNode }) {
  const t = useTranslations("evidence");
  return (
    <QueryState query={useSignals(applicantId)}>
      {(report) => {
        const group = report.rules.flatMap((rule) => rule.groups).findLast((item) => item.code === code);
        return group ? children(group, report) : <p>{t("problem.missing")}</p>;
      }}
    </QueryState>
  );
}

function BrokenRow({ applicantId }: StepProps) {
  return (
    <Found applicantId={applicantId} code="statement_arithmetic">
      {(group, report) => <GroupView group={group} report={report} />}
    </Found>
  );
}

function DisagreeingMessage({ applicantId }: StepProps) {
  return (
    <Found applicantId={applicantId} code="statement_mismatch">
      {(group) => <Message applicantId={applicantId} eventId={group.event_ids[0]} />}
    </Found>
  );
}

function Message({ applicantId, eventId }: StepProps & { eventId: string }) {
  return <QueryState query={useNumberSource(applicantId, eventId)}>{(source) => <NumberSourceView source={source} />}</QueryState>;
}
