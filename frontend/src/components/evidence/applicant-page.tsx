"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useId } from "react";
import { type ApplicantSummary, useApplicants } from "./data";
import { QueryState } from "./query-state";
import { RecordViewer } from "./record-viewer";

type Key = NonNullable<ApplicantSummary["key"]>;

export function useApplicantName() {
  const t = useTranslations("evidence");
  return (applicant: Pick<ApplicantSummary, "key" | "applicant_id">) =>
    applicant.key ? t(`applicants.${applicant.key}`) : t("applicants.other", { id: applicant.applicant_id.slice(0, 8) });
}

/**
 * Lets the officer choose an applicant and keeps the choice in the address, so links between these pages carry it.
 * `?applicant=` takes an identifier or a synthetic applicant's key, such as `/gaming?applicant=patterns`.
 */
export function ApplicantPage({ prefer, children }: { prefer: Key; children: (applicantId: string) => React.ReactNode }) {
  return (
    <Suspense>
      <Chooser prefer={prefer}>{children}</Chooser>
    </Suspense>
  );
}

function Chooser({ prefer, children }: { prefer: Key; children: (applicantId: string) => React.ReactNode }) {
  const t = useTranslations("evidence");
  const name = useApplicantName();
  const applicants = useApplicants();
  const router = useRouter();
  const pathname = usePathname();
  const asked = useSearchParams().get("applicant");
  const id = useId();
  return (
    <QueryState query={applicants}>
      {(list) => {
        const chosen = asked
          ? list.find((item) => item.applicant_id === asked || item.key === asked)
          : (list.find((item) => item.key === prefer) ?? list[0]);
        if (list.length === 0) return <p>{t("problem.none")}</p>;
        return (
          <div className="space-y-8">
            <div className="max-w-md space-y-1">
              <label htmlFor={id} className="font-medium">
                {t("applicant")}
              </label>
              <select
                id={id}
                value={chosen?.applicant_id ?? ""}
                onChange={(event) => router.replace(`${pathname}?applicant=${event.target.value}`, { scroll: false })}
                className="h-12 w-full rounded-lg border border-input bg-card px-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                {!chosen && <option value="">{t("problem.missing")}</option>}
                {list.map((item) => (
                  <option key={item.applicant_id} value={item.applicant_id}>
                    {name(item)}
                  </option>
                ))}
              </select>
            </div>
            {chosen ? (
              <RecordViewer key={chosen.applicant_id} applicantId={chosen.applicant_id}>
                {children(chosen.applicant_id)}
              </RecordViewer>
            ) : (
              <p role="alert">{t("problem.missing")}</p>
            )}
          </div>
        );
      }}
    </QueryState>
  );
}
