"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Suspense, useId, useState } from "react";
import { EvidenceBasePath } from "@/components/evidence/data";
import { QueryState } from "@/components/evidence/query-state";
import { RecordsById } from "@/components/evidence/record-list";
import { RecordViewer } from "@/components/evidence/record-viewer";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { formatTaka } from "@/lib/format";
import { type Applicant, BASE, useApplicants } from "./data";

/** A calendar month such as 2026-11. Western digits in both languages, like formatTaka. */
export function formatMonth(month: string, locale: Locale): string {
  return new Intl.DateTimeFormat(locale === "bn" ? "bn-BD-u-nu-latn" : "en-GB", {
    timeZone: "UTC",
    month: "long",
    year: "numeric",
  }).format(new Date(`${month}-01T00:00:00Z`));
}

/** Money, or the word for unknown. A missing amount is never shown as zero. */
export function useMoney() {
  const t = useTranslations("evidence");
  const locale = useLocale();
  return (amount: string | null | undefined) => (amount == null ? t("unknown") : formatTaka(amount, locale));
}

/** Lets the reader choose a person. `?applicant=` takes an identifier or a key, as on the evidence pages. */
export function ApplicantPage(props: { prefer: NonNullable<Applicant["key"]>; children: (applicantId: string) => React.ReactNode }) {
  return (
    <Suspense>
      <Chooser {...props} />
    </Suspense>
  );
}

function Chooser({ prefer, children }: { prefer: NonNullable<Applicant["key"]>; children: (applicantId: string) => React.ReactNode }) {
  const t = useTranslations("borrower");
  const evidence = useTranslations("evidence");
  const applicants = useApplicants();
  const router = useRouter();
  const pathname = usePathname();
  const asked = useSearchParams().get("applicant");
  const id = useId();
  const name = ({ key, applicant_id }: Applicant) =>
    key === "habib" || key === "shirin"
      ? t(`people.${key}`)
      : key
        ? evidence(`applicants.${key}`)
        : evidence("applicants.other", { id: applicant_id.slice(0, 8) });
  return (
    <QueryState query={applicants}>
      {(list) => {
        if (list.length === 0) return <p>{evidence("problem.none")}</p>;
        const chosen = asked
          ? list.find((item) => item.applicant_id === asked || item.key === asked)
          : (list.find((item) => item.key === prefer) ?? list[0]);
        return (
          <div className="space-y-8">
            <div className="max-w-md space-y-1">
              <label htmlFor={id} className="font-medium">
                {t("person")}
              </label>
              <select
                id={id}
                value={chosen?.applicant_id ?? ""}
                onChange={(event) => router.replace(`${pathname}?applicant=${event.target.value}`, { scroll: false })}
                className="h-12 w-full rounded-lg border border-input bg-card px-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                {!chosen && <option value="">{evidence("problem.missing")}</option>}
                {list.map((item) => (
                  <option key={item.applicant_id} value={item.applicant_id}>
                    {name(item)}
                  </option>
                ))}
              </select>
            </div>
            {chosen ? (
              <EvidenceBasePath value={BASE}>
                <RecordViewer key={chosen.applicant_id} applicantId={chosen.applicant_id}>
                  {children(chosen.applicant_id)}
                </RecordViewer>
              </EvidenceBasePath>
            ) : (
              <p role="alert">{evidence("problem.missing")}</p>
            )}
          </div>
        );
      }}
    </QueryState>
  );
}

/** Opens the records behind a statement. Each record then opens its SMS. */
export function Records({ applicantId, ids, label }: { applicantId: string; ids: string[]; label?: string }) {
  const t = useTranslations("evidence");
  const [open, setOpen] = useState(false);
  if (ids.length === 0) return null;
  return (
    <div className="space-y-3">
      <Button variant="outline" className="h-auto min-h-11 px-4 whitespace-normal" aria-expanded={open} onClick={() => setOpen(!open)}>
        {label ? `${label} (${ids.length})` : t("checks.records", { count: ids.length })}
      </Button>
      {open && <RecordsById applicantId={applicantId} ids={ids} />}
    </div>
  );
}

/** The amount is always written beside the bar, so the bar itself is hidden from screen readers. */
export function Bar({ percent }: { percent: number }) {
  return (
    <div aria-hidden className="h-2">
      <div className="h-full rounded-r-sm bg-chart-1" style={{ width: `${percent}%` }} />
    </div>
  );
}

export function Amounts({ rows }: { rows: { label: string; value: string; strong?: boolean }[] }) {
  return (
    <dl className="divide-y rounded-xl border bg-card">
      {rows.map(({ label, value, strong }) => (
        <div key={label} className="flex flex-wrap justify-between gap-x-4 px-4 py-2.5">
          <dt className={strong ? "font-semibold" : "text-muted-foreground"}>{label}</dt>
          <dd className="font-semibold tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
