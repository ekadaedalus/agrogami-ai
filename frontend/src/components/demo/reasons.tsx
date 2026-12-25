"use client";

import { useLocale, useTranslations } from "next-intl";
import { formatFigure } from "@/components/evidence/format";
import { QueryState } from "@/components/evidence/query-state";
import { cn } from "@/lib/utils";
import { type Reasons, useReasons } from "./data";

/** The score and what moved it. */
export function ScoreReasons({ result }: { result: Reasons }) {
  const t = useTranslations("demo.score");
  const evidence = useTranslations("evidence");
  if (result.display_score === null) return <p className="border-l-4 border-ember pl-4 text-lg">{t("none")}</p>;
  return (
    <div className="space-y-6">
      <div>
        <p className="text-muted-foreground">{evidence("console.score")}</p>
        <p className="text-5xl font-semibold tabular-nums" data-testid="score">
          {result.display_score}
        </p>
        <p className="max-w-prose text-sm text-muted-foreground">{evidence("console.scoreRange")}</p>
      </div>
      {result.reasons.length > 0 && <ReasonList reasons={result.reasons} days={result.window_days} />}
    </div>
  );
}

/** How far each measure moved the model, and that this is not a cause. Bar lengths and figures come from the server. */
export function ReasonList({ reasons, days }: { reasons: Reasons["reasons"]; days: number }) {
  const t = useTranslations("demo.score");
  const evidence = useTranslations("evidence");
  const measure = useTranslations("trust.modelCard.features");
  const locale = useLocale();
  return (
    <div className="max-w-2xl space-y-2">
      <h3 className="text-lg font-semibold">{t("reasons", { days })}</h3>
      <ul className="divide-y rounded-xl border bg-card">
        {reasons.map((reason) => (
          <li key={reason.name} className="space-y-1.5 px-4 py-3">
            <div className="flex flex-wrap justify-between gap-x-4">
              <span className="font-medium">{measure(reason.name)}</span>
              <span className="tabular-nums">
                {formatFigure(reason, locale, {
                  unknown: evidence("unknown"),
                  days: (count) => evidence("days", { count: String(Number(count)) }),
                })}
              </span>
            </div>
            <div aria-hidden className="h-2 overflow-hidden rounded-sm bg-muted">
              <div
                className={cn("h-full", reason.effect === "raises_risk" ? "bg-ember" : "bg-chart-3")}
                style={{ width: `${reason.share_percent}%` }}
              />
            </div>
            <p className="text-sm text-muted-foreground">{t(`effect.${reason.effect}`, { share: reason.share_percent })}</p>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted-foreground">{t("note")}</p>
    </div>
  );
}

export function LoadedReasons({ applicantId }: { applicantId: string }) {
  return <QueryState query={useReasons(applicantId)}>{(result) => <ScoreReasons result={result} />}</QueryState>;
}
