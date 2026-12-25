"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { cn } from "@/lib/utils";
import { type ApplicantOverview, type Figure, useApplicant } from "./data";
import { formatFigure } from "./format";
import { QueryState } from "./query-state";
import { RecordsById } from "./record-list";

/** Tap a number to see the records it adds up. */
export function Figures({ overview }: { overview: ApplicantOverview }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const [chosen, setChosen] = useState<Figure["name"] | null>(null);
  const figure = overview.figures.find((item) => item.name === chosen);
  return (
    <div className="space-y-6">
      <div>
        <p className="mb-2 text-sm text-muted-foreground">{t("sources.window", { days: overview.window_days })}</p>
        <ul className="grid gap-px overflow-hidden rounded-xl border bg-card sm:grid-cols-2 xl:grid-cols-3">
          {overview.figures.map((item) => (
            <li key={item.name} className="outline outline-border">
              <button
                type="button"
                aria-pressed={item.name === chosen}
                onClick={() => setChosen(item.name === chosen ? null : item.name)}
                className={cn(
                  "h-full min-h-24 w-full px-4 py-3 text-left outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset",
                  item.name === chosen && "bg-accent shadow-[inset_4px_0_0_var(--ember)]",
                )}
              >
                <span className="block text-sm text-muted-foreground">{t(`figures.${item.name}`)}</span>
                <span className="block text-xl font-semibold tabular-nums underline decoration-dotted underline-offset-4">
                  {formatFigure(item, locale, { unknown: t("unknown"), days: (count) => t("days", { count }) })}
                </span>
                <span className="block text-sm text-muted-foreground">
                  {!item.complete ? t("partial") : item.event_ids.length > 0 && t("records", { count: item.event_ids.length })}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      {figure ? (
        <section aria-live="polite" className="space-y-3">
          <h2 className="text-xl font-semibold">
            {t("sources.behind")}: {t(`figures.${figure.name}`)}
          </h2>
          {figure.event_ids.length ? (
            <RecordsById key={figure.name} applicantId={overview.applicant_id} ids={figure.event_ids} />
          ) : (
            <p className="text-muted-foreground">{t("noRecords")}</p>
          )}
        </section>
      ) : (
        <p className="text-muted-foreground">{t("sources.choose")}</p>
      )}
    </div>
  );
}

export function LoadedFigures({ applicantId }: { applicantId: string }) {
  return <QueryState query={useApplicant(applicantId)}>{(overview) => <Figures overview={overview} />}</QueryState>;
}
