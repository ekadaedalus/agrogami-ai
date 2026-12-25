"use client";

import { ChevronRightIcon } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { formatTaka } from "@/lib/format";
import { cn } from "@/lib/utils";
import { type LedgerRow, useLedger } from "./data";
import { formatTime } from "./format";
import { QueryState } from "./query-state";
import { useOpenRecord } from "./record-viewer";

const PAGE = 15;
const COUNTED = new Set<LedgerRow["effect"]>(["money_in", "money_out"]);

/** Ledger rows as large tap targets. Each opens the SMS and statement row it came from. */
export function RecordList({ rows, page = PAGE }: { rows: LedgerRow[]; page?: number }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const open = useOpenRecord();
  const [shown, setShown] = useState(page);
  return (
    <div className="space-y-3">
      <ul className="divide-y rounded-xl border bg-card">
        {rows.slice(0, shown).map((row) => (
          <li key={row.event_id}>
            <button
              type="button"
              onClick={() => open(row.event_id)}
              className="flex min-h-16 w-full items-center gap-3 px-4 py-2.5 text-left outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-baseline gap-x-2">
                  <span className="font-medium">{t(`kind.${row.kind}`)}</span>
                  <span className="text-sm break-all text-muted-foreground">{row.party}</span>
                </span>
                <span className="block text-sm text-muted-foreground">{formatTime(row.time, locale)}</span>
                <span className={cn("block text-sm", row.effect === "review" ? "font-medium text-foreground" : "text-muted-foreground")}>
                  {t(`effect.${row.effect}`)}
                </span>
              </span>
              <span
                className={cn(
                  "shrink-0 text-right font-semibold tabular-nums",
                  !COUNTED.has(row.effect) && "font-normal text-muted-foreground",
                )}
              >
                {row.amount === null ? t("unknown") : `${SIGN[row.direction]}${formatTaka(row.amount, locale)}`}
              </span>
              <ChevronRightIcon aria-hidden className="size-4 shrink-0 text-muted-foreground" />
            </button>
          </li>
        ))}
      </ul>
      {rows.length > shown && (
        <Button variant="outline" className="h-11 px-4" onClick={() => setShown(shown + page * 2)}>
          {t("showMore", { count: rows.length - shown })}
        </Button>
      )}
    </div>
  );
}

const SIGN = { INFLOW: "+", OUTFLOW: "−", NEUTRAL: "", UNKNOWN: "" } as const;

/** The records named by a figure or a failed check, read from the applicant's ledger. */
export function RecordsById({ applicantId, ids }: { applicantId: string; ids: string[] }) {
  const ledger = useLedger(applicantId);
  return (
    <QueryState query={ledger}>
      {(rows) => {
        const wanted = new Set(ids);
        return <RecordList rows={rows.filter((row) => wanted.has(row.event_id))} />;
      }}
    </QueryState>
  );
}
