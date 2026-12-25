"use client";

import { useFormatter, useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/lib/api";
import { formatTaka } from "@/lib/format";
import { useSignOut } from "./access";
import { applicantsSchema, useLending, type Accesses, type Assessment } from "./data";

/** Digits stay Western in both languages, like the money format. */
export function DateText({ value, time = false }: { value: string; time?: boolean }) {
  const format = useFormatter();
  return (
    <time dateTime={value}>
      {format.dateTime(new Date(value), {
        dateStyle: "medium",
        ...(time && { timeStyle: "short" }),
        numberingSystem: "latn",
      })}
    </time>
  );
}

/** Missing money is written as unknown, never as zero. */
export function Money({ value }: { value: string | null }) {
  const locale = useLocale();
  const t = useTranslations("lending");
  return value === null ? <span className="text-muted-foreground">{t("unknown")}</span> : formatTaka(value, locale);
}

export function Panel({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="space-y-4 border-t pt-6">
      <div className="space-y-1">
        <h2 className="text-xl font-semibold">{title}</h2>
        {note && <p className="max-w-prose text-muted-foreground">{note}</p>}
      </div>
      {children}
    </section>
  );
}

export function Loading() {
  const t = useTranslations("lending");
  return <p className="text-muted-foreground">{t("loading")}</p>;
}

/** Explains a failed request by its status only; the server's own text is never shown. */
export function Problem({ error, retry }: { error: Error; retry?: () => void }) {
  const t = useTranslations("lending");
  const signOut = useSignOut();
  const status = error instanceof ApiError ? error.status : 0;
  return (
    <div role="alert" className="max-w-prose space-y-3 border-l-4 border-destructive pl-4">
      <p>
        {status === 401
          ? t("problem.signedOut")
          : status === 403
            ? t("problem.refused")
            : status === 409
              ? t("problem.noEvidence")
              : status === 503
                ? t("problem.unavailable")
                : t("problem.failed")}
      </p>
      {status === 401 ? (
        <Button variant="outline" className="h-11 px-4" onClick={signOut}>
          {t("access.signInAgain")}
        </Button>
      ) : (
        retry && (
          <Button variant="outline" className="h-11 px-4" onClick={retry}>
            {t("retry")}
          </Button>
        )
      )}
    </div>
  );
}

const KNOWN = {
  "600bbe3a-8b59-52ab-99d1-dc12d222b438": "rahim",
  "fcba6da1-0b92-4a08-a776-664830b25a37": "withheld",
} as const;

export function ApplicantName({ id, label }: { id: string; label: string | null }) {
  const t = useTranslations("lending");
  const known = KNOWN[id as keyof typeof KNOWN];
  return known ? t(`applicants.${known}`) : (label ?? t("applicants.other", { id: id.slice(0, 8) }));
}

/** Lets the visitor choose whose record to act on, then renders the page for that person. */
export function ApplicantPicker({ children }: { children: (applicantId: string) => React.ReactNode }) {
  const t = useTranslations("lending");
  const applicants = useLending("/api/v1/lending/applicants", applicantsSchema);
  const [chosen, setChosen] = useState<string>();
  if (applicants.isPending) return <Loading />;
  if (applicants.isError) return <Problem error={applicants.error} retry={applicants.refetch} />;
  if (applicants.data.length === 0) return <p className="max-w-prose">{t("noApplicants")}</p>;
  const current = chosen ?? applicants.data[0].applicant_id;
  return (
    <div className="space-y-8">
      <Choices legend={t("whose")}>
        {applicants.data.map(({ applicant_id, label }) => (
          <Choice
            key={applicant_id}
            type="radio"
            name="applicant"
            checked={applicant_id === current}
            onChange={() => setChosen(applicant_id)}
          >
            <ApplicantName id={applicant_id} label={label} />
          </Choice>
        ))}
      </Choices>
      <div key={current} className="space-y-8">
        {children(current)}
      </div>
    </div>
  );
}

export function Choices({ legend, children }: { legend: string; children: React.ReactNode }) {
  return (
    <fieldset className="space-y-2">
      <legend className="pb-2 font-medium">{legend}</legend>
      <div className="flex flex-wrap gap-2">{children}</div>
    </fieldset>
  );
}

export function Choice({ children, ...input }: React.ComponentProps<"input">) {
  return (
    <label className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border bg-card px-3 py-2 has-checked:border-primary has-checked:bg-accent has-focus-visible:ring-3 has-focus-visible:ring-ring/50">
      <input {...input} className="size-4 shrink-0 accent-primary outline-none" />
      <span>{children}</span>
    </label>
  );
}

export function Days({ value, onChange }: { value: number; onChange: (days: number) => void }) {
  const t = useTranslations("lending");
  return (
    <Choices legend={t("howLong")}>
      {[7, 30, 90].map((days) => (
        <Choice key={days} type="radio" name="days" checked={value === days} onChange={() => onChange(days)}>
          {t("days", { days: String(days) })}
        </Choice>
      ))}
    </Choices>
  );
}

/** The stored result in words. A withheld score is stated as withheld, never as a low score. */
export function AssessmentLine({ assessment }: { assessment: Assessment }) {
  const t = useTranslations("lending.assessment");
  if (assessment.score !== null)
    return (
      <div>
        <p className="text-2xl font-semibold">{t("score", { score: String(assessment.score) })}</p>
        <p className="text-muted-foreground">{t("scoreNote")}</p>
      </div>
    );
  return (
    <div>
      <p className="text-2xl font-semibold">{t("withheld")}</p>
      <p className="text-muted-foreground">
        {assessment.status === "INSUFFICIENT_EVIDENCE"
          ? t("insufficient")
          : assessment.status === null
            ? t("none")
            : t("needsReview")}
      </p>
    </div>
  );
}

export function AccessLog({ accesses }: { accesses: Accesses }) {
  const t = useTranslations("lending");
  if (accesses.length === 0) return <p className="text-muted-foreground">{t("log.empty")}</p>;
  return (
    <ul className="divide-y rounded-lg border bg-card">
      {accesses.map((access, index) => (
        <li key={`${access.created_at}-${index}`} className="flex flex-wrap justify-between gap-x-6 gap-y-1 px-4 py-3">
          <div>
            <p className="font-medium">
              {access.lender_name ?? t("log.staff")}
              <span className="font-normal text-muted-foreground">
                {" "}
                · {t(`log.actor.${access.actor}`)} · {t(`log.channel.${access.channel}`)}
              </span>
            </p>
            <p className="text-sm text-muted-foreground">
              {access.sections.map((section) => t(`sections.${section}.name`)).join(", ")}
            </p>
          </div>
          <div className="text-sm sm:text-right">
            <p className={access.allowed ? "" : "font-medium text-destructive"}>
              {access.reason ? t(`log.refused.${access.reason}`) : t("log.opened")}
              {access.times > 1 && <> · {t("log.times", { count: access.times })}</>}
            </p>
            <p className="text-muted-foreground">
              <DateText value={access.created_at} time />
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}
