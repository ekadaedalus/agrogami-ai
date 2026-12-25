"use client";

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import { formatTaka } from "@/lib/format";
import { cn } from "@/lib/utils";
import { type Affordability, type LoanTerms, useAffordability } from "./data";
import { QueryState } from "./query-state";
import { RecordsById } from "./record-list";

const START: LoanTerms = { amount: "30000", months: "12", yearly_charge_percent: "12", share_percent: "40" };
const CHOICES = {
  months: ["3", "6", "9", "12", "18", "24"],
  yearly_charge_percent: ["0", "6", "9", "12", "18", "24"],
  share_percent: ["20", "30", "40", "50"],
} as const;
const [MIN, MAX, STEP] = [1000, 200000, 1000];
const isAmount = (text: string) => /^\d{4,6}$/.test(text) && Number(text) >= MIN && Number(text) <= MAX;

/** Passes a changing value on at most once per interval, so the result follows a drag without a request per pixel. */
function useThrottled<Value>(value: Value, milliseconds: number): Value {
  const [passed, setPassed] = useState(value);
  const last = useRef(0);
  useEffect(() => {
    const timer = setTimeout(
      () => {
        last.current = Date.now();
        setPassed(value);
      },
      Math.max(0, last.current + milliseconds - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [value, milliseconds]);
  return passed;
}

/** Drag a loan amount. Only the amount is held here; every figure shown comes back from the server. */
export function Loan({ applicantId }: { applicantId: string }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const id = useId();
  const [terms, setTerms] = useState(START);
  const [typed, setTyped] = useState(START.amount);
  const asked = useThrottled(terms, 250);
  const result = useAffordability(applicantId, asked);
  const calculating = asked !== terms || result.isFetching;
  const setAmount = (amount: string) => {
    setTyped(amount);
    if (isAmount(amount)) setTerms((current) => ({ ...current, amount }));
  };
  return (
    <div className="grid max-w-5xl gap-8 lg:grid-cols-2">
      <section className="space-y-6">
        <div>
          <p id={`${id}-amount`} className="font-medium">
            {t("loan.amount")}
          </p>
          <p className="text-4xl font-semibold tabular-nums">{formatTaka(terms.amount, locale)}</p>
          <Slider
            aria-labelledby={`${id}-amount`}
            min={MIN}
            max={MAX}
            step={STEP}
            largeStep={STEP * 10}
            value={[Number(terms.amount)]}
            onValueChange={(value) => setAmount(String(Array.isArray(value) ? value[0] : value))}
            className="py-4 [&_[data-slot=slider-thumb]]:size-7 [&_[data-slot=slider-thumb]]:border-2 [&_[data-slot=slider-thumb]]:border-primary [&_[data-slot=slider-track]]:h-2"
          />
          <div className="flex justify-between text-sm text-muted-foreground tabular-nums">
            <span>{formatTaka(String(MIN), locale)}</span>
            <span>{formatTaka(String(MAX), locale)}</span>
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1">
            <label htmlFor={`${id}-exact`} className="text-sm font-medium">
              {t("loan.exact")}
            </label>
            <Input
              id={`${id}-exact`}
              inputMode="numeric"
              value={typed}
              aria-invalid={!isAmount(typed)}
              aria-describedby={isAmount(typed) ? undefined : `${id}-invalid`}
              onChange={(event) => setAmount(event.target.value.trim())}
              className="h-11 bg-card text-base"
            />
            {!isAmount(typed) && (
              <p id={`${id}-invalid`} className="text-sm text-destructive">
                {t("loan.invalid", { min: MIN, max: MAX })}
              </p>
            )}
          </div>
          {(
            [
              ["months", "loan.months"],
              ["yearly_charge_percent", "loan.charge"],
              ["share_percent", "loan.share"],
            ] as const
          ).map(([name, label]) => (
            <div key={name} className="space-y-1">
              <label htmlFor={`${id}-${name}`} className="text-sm font-medium">
                {t(label)}
              </label>
              <select
                id={`${id}-${name}`}
                value={terms[name]}
                onChange={(event) => setTerms({ ...terms, [name]: event.target.value })}
                className="h-11 w-full rounded-lg border border-input bg-card px-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                {CHOICES[name].map((choice) => (
                  <option key={choice}>{choice}</option>
                ))}
              </select>
            </div>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">{t("loan.assumptions")}</p>
      </section>
      <section aria-busy={calculating} className={cn("space-y-6 transition-opacity", calculating && "opacity-60")}>
        <QueryState query={result}>{(data) => <LoanResult applicantId={applicantId} result={data} />}</QueryState>
        <p className="sr-only" role="status">
          {calculating ? t("loan.calculating") : result.data ? t(`loan.status.${result.data.status}`) : ""}
        </p>
      </section>
    </div>
  );
}

export function LoanResult({ applicantId, result }: { applicantId: string; result: Affordability }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  const { instalment, limit } = result;
  if (instalment === null || limit === null) {
    return (
      <div className="space-y-3 border-l-4 border-ember pl-4">
        <p className="text-lg font-medium">{t(`loan.status.${result.status}`)}</p>
        {result.failed_checks.length > 0 && (
          <p>{t("loan.blocked", { checks: result.failed_checks.map((check) => t(`checks.name.${check}`)).join(", ") })}</p>
        )}
        <Link href={`/next-steps?applicant=${applicantId}`} className="font-medium underline underline-offset-4">
          {t("loan.seeFix")}
        </Link>
      </div>
    );
  }
  // Bar lengths only. The figures beside them are the server's own text.
  const longest = Math.max(Number(instalment), Number(limit), 1);
  const fits = result.status === "within";
  return (
    <>
      <p className={cn("border-l-4 pl-4 text-lg font-medium", fits ? "border-chart-3" : "border-destructive")}>
        {t(`loan.status.${result.status}`)}
      </p>
      <dl className="space-y-3">
        {(
          [
            ["instalment", instalment, fits ? "bg-chart-3" : "bg-destructive"],
            ["limit", limit, "bg-primary"],
          ] as const
        ).map(([name, value, color]) => (
          <div key={name}>
            <div className="flex flex-wrap justify-between gap-x-4">
              <dt>{t(`loan.${name}`)}</dt>
              <dd className="font-semibold tabular-nums">{formatTaka(value, locale)}</dd>
            </div>
            <div aria-hidden className="h-3 overflow-hidden rounded-sm bg-muted">
              <div className={cn("h-full", color)} style={{ width: `${(Number(value) / longest) * 100}%` }} />
            </div>
          </div>
        ))}
      </dl>
      {result.largest_loan !== null && <p>{t("loan.largest", { amount: formatTaka(result.largest_loan, locale) })}</p>}
      <div>
        <h2 className="mb-2 text-xl font-semibold">{t("loan.formula")}</h2>
        <ol className="divide-y rounded-xl border bg-card">
          {result.steps.map((step) => (
            <li key={step.id} className="px-4 py-2.5">
              <span className="block text-sm text-muted-foreground">{t(`loan.step.${step.id}`)}</span>
              <span className="flex flex-wrap items-baseline justify-between gap-x-4 tabular-nums">
                <span className="break-words">{step.expression}</span>
                <span className="ml-auto font-semibold">= {formatTaka(step.value, locale)}</span>
              </span>
            </li>
          ))}
        </ol>
      </div>
      <Button variant="outline" className="h-11 px-4" aria-expanded={open} onClick={() => setOpen(!open)}>
        {t("loan.cashRecords")} ({result.cash_flow_event_ids.length})
      </Button>
      {open && <RecordsById applicantId={applicantId} ids={result.cash_flow_event_ids} />}
    </>
  );
}
