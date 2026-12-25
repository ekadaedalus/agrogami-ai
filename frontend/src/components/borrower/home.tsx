"use client";

import { CheckIcon, CircleAlertIcon } from "lucide-react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { formatDay } from "@/components/evidence/format";
import { QueryState } from "@/components/evidence/query-state";
import { buttonVariants } from "@/components/ui/button";
import { isBuilt } from "@/lib/features";
import { cn } from "@/lib/utils";
import { type BorrowerHome, useHome } from "./data";
import { Amounts, ApplicantPage, formatMonth, useMoney } from "./parts";

export function Home({ home }: { home: BorrowerHome }) {
  const t = useTranslations("borrower");
  const locale = useLocale();
  const money = useMoney();
  const problems = home.checks.flatMap((check) => check.problems);
  return (
    <div className="max-w-md space-y-10">
      <section className="space-y-2">
        <h2 className="text-lg font-medium text-muted-foreground">{t("home.strength")}</h2>
        <p className="text-3xl font-semibold">{t(`home.level.${home.strength}`)}</p>
        <p>{t(`home.meaning.${home.strength}`)}</p>
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("home.why")}</h2>
        <ul className="divide-y rounded-xl border bg-card">
          {home.checks.flatMap((check) =>
            check.passed ? (
              <Reason key={check.id} good text={t(`home.good.${check.id}`, { days: home.window_days })} />
            ) : (
              check.problems.map((problem) => (
                <Reason key={problem.code} text={t(`home.reason.${problem.code}`, { count: problem.count })} />
              ))
            ),
          )}
        </ul>
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("home.next")}</h2>
        {problems.length === 0 ? (
          <p>{t("home.nothing")}</p>
        ) : (
          <ol className="list-decimal space-y-3 pl-6">
            {problems.map((problem) => (
              <li key={problem.code}>
                {t(`home.step.${problem.code}`)}
                {problem.dates.length > 0 && (
                  <span className="block text-sm text-muted-foreground tabular-nums">
                    {problem.dates
                      .map(({ first, last }) =>
                        first === last ? formatDay(first, locale) : `${formatDay(first, locale)} – ${formatDay(last, locale)}`,
                      )
                      .join(", ")}
                  </span>
                )}
              </li>
            ))}
          </ol>
        )}
        {problems.length > 0 && isBuilt("addEvidence") && (
          <Link href="/add-evidence" className={cn(buttonVariants(), "h-12 w-full text-base")}>
            {t("home.add")}
          </Link>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("home.months")}</h2>
        <p className="text-sm text-muted-foreground">{t("home.monthsNote")}</p>
        {home.months.length === 0 && <p>{t("home.noMonths")}</p>}
        {home.months.map((month) => (
          <div key={month.month} className="space-y-1">
            <h3 className="font-medium">
              {formatMonth(month.month, locale)}
              {!month.complete && (
                <span className="font-normal text-muted-foreground"> · {t(month.so_far ? "home.soFar" : "home.partial")}</span>
              )}
            </h3>
            <Amounts
              rows={[
                { label: t("home.in"), value: money(month.business) },
                ...(Number(month.abroad) ? [{ label: t("home.abroad"), value: money(month.abroad) }] : []),
                ...(Number(month.loan) ? [{ label: t("home.loan"), value: money(month.loan) }] : []),
                { label: t("home.out"), value: money(month.out) },
              ]}
            />
          </div>
        ))}
      </section>
    </div>
  );
}

function Reason({ good = false, text }: { good?: boolean; text: string }) {
  const t = useTranslations("borrower");
  const Icon = good ? CheckIcon : CircleAlertIcon;
  return (
    <li className="flex gap-3 px-4 py-3">
      <Icon aria-hidden className={cn("mt-1 size-5 shrink-0", good ? "text-chart-3" : "text-ember")} />
      <span>
        <span className="sr-only">{t(good ? "home.isGood" : "home.isMissing")}: </span>
        {text}
      </span>
    </li>
  );
}

const LoadedHome = ({ applicantId }: { applicantId: string }) => (
  <QueryState query={useHome(applicantId)}>{(home) => <Home home={home} />}</QueryState>
);

export const BorrowerContent = () => <ApplicantPage prefer="shirin">{(id) => <LoadedHome applicantId={id} />}</ApplicantPage>;
