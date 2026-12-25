"use client";

import { CheckIcon, TriangleAlertIcon } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useTransactionType } from "@/components/transaction-type";
import { formatTaka } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { NumberSource, SmsField, StatementRow } from "./data";
import { formatTime } from "./format";

type RowField = "event_timestamp" | "transaction_type" | "counterparty" | "money_out" | "money_in" | "fee" | "balance" | "transaction_reference";

/** One record: the SMS with its exact words marked, beside the statement row with the same transaction ID. */
export function NumberSourceView({ source }: { source: NumberSource }) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const [active, setActive] = useState<SmsField>("amount");
  const { event, sms, statement } = source;
  return (
    <div className="space-y-5">
      <div>
        <p className="text-2xl font-semibold tabular-nums">
          {event.amount === null ? t("unknown") : formatTaka(event.amount, locale)}
        </p>
        <p className="text-muted-foreground">
          {t(`kind.${event.kind}`)}, {formatTime(event.time, locale)}
        </p>
        <p className="text-muted-foreground">{t(`effect.${event.effect}`)}</p>
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <section aria-labelledby="source-sms" className="min-w-0 space-y-2">
          <h3 id="source-sms" className="font-semibold">
            {t("source.sms")}
          </h3>
          {sms === null && <p className="text-muted-foreground">{t("source.noSms")}</p>}
          {sms && sms.status !== "shown" && (
            <p className="border-l-4 border-ember pl-3">{t(sms.status === "missing" ? "source.missing" : "source.changed")}</p>
          )}
          {sms?.status === "shown" && (
            <>
              <p className="rounded-2xl rounded-tl-sm bg-secondary px-4 py-3 leading-loose break-words" data-testid="sms-text">
                {sms.segments.map((segment, index) => {
                  const { field } = segment;
                  if (field === null) return <span key={index}>{segment.text}</span>;
                  return (
                    <button
                      key={index}
                      type="button"
                      aria-pressed={field === active}
                      title={t(`source.field.${field}`)}
                      onClick={() => setActive(field)}
                      className={cn(
                        "inline rounded-sm px-0.5 text-left underline decoration-dotted underline-offset-4 outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                        field === active && "bg-ember/35 font-semibold decoration-solid",
                      )}
                    >
                      {segment.text}
                    </button>
                  );
                })}
              </p>
              <p className="text-sm text-muted-foreground">{t("source.tapWords")}</p>
            </>
          )}
        </section>

        <section aria-labelledby="source-statement" className="min-w-0 space-y-2">
          <h3 id="source-statement" className="font-semibold">
            {t("source.statement")}
          </h3>
          {statement.status !== "matched" && <p className="text-muted-foreground">{t(`source.${statement.status}`)}</p>}
          {statement.row && (
            <>
              <StatementRowView row={statement.row} active={sms?.status === "shown" ? active : null} comparison={statement.comparison} />
              {statement.comparison.length > 0 && <Agreement agrees={statement.comparison.every((item) => item.agrees)} />}
              {statement.generated && <p className="text-sm text-muted-foreground">{t("source.generated")}</p>}
            </>
          )}
        </section>
      </div>

      {source.changes.length > 0 && (
        <section aria-labelledby="source-changes" className="space-y-2 border-t pt-4">
          <h3 id="source-changes" className="font-semibold">
            {t("source.changes")}
          </h3>
          <ul className="space-y-3">
            {source.changes.map((change) => (
              <li key={change.created_at}>
                {change.fields.length > 0 && (
                  <p>{t("source.changedFields", { fields: change.fields.map((field) => t(`source.field.${field}`)).join(", ") })}</p>
                )}
                <p className="text-sm break-words text-muted-foreground">
                  {change.reason} ({change.reviewer_alias}, {formatTime(change.created_at, locale)})
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function Agreement({ agrees }: { agrees: boolean }) {
  const t = useTranslations("evidence");
  const Icon = agrees ? CheckIcon : TriangleAlertIcon;
  return (
    <p className={cn("flex items-start gap-2 font-medium", !agrees && "text-destructive")}>
      <Icon aria-hidden className="mt-1 size-4 shrink-0" />
      {t(agrees ? "source.allAgree" : "source.disagree")}
    </p>
  );
}

/** A statement row as it was printed. `active` marks the fact chosen in the SMS. */
export function StatementRowView({
  row,
  active = null,
  comparison = [],
}: {
  row: StatementRow;
  active?: SmsField | null;
  comparison?: NumberSource["statement"]["comparison"];
}) {
  const t = useTranslations("evidence");
  const locale = useLocale();
  const type = useTransactionType();
  const amountField: RowField = row.money_out === null ? "money_in" : "money_out";
  const cells: [RowField, string | null][] = [
    ["event_timestamp", formatTime(row.time, locale)],
    ["transaction_type", type(row.label)],
    ["counterparty", row.party],
    [amountField, row.money_out ?? row.money_in],
    ["fee", row.fee],
    ["balance", row.balance],
    ["transaction_reference", row.reference],
  ];
  const conflicts = new Map(comparison.filter((item) => !item.agrees).map((item) => [item.field, item.sms]));
  return (
    <>
      <dl className="overflow-hidden rounded-xl border bg-card">
        {cells.map(([field, value]) => {
          const isMoney = field === amountField || field === "fee" || field === "balance";
          const compared = field === amountField ? "amount" : field === "event_timestamp" ? "time" : isMoney ? (field as "fee" | "balance") : null;
          const conflict = compared ? conflicts.get(compared) : undefined;
          const show = (text: string) => (isMoney ? formatTaka(text, locale) : text);
          return (
            <div
              key={field}
              data-active={(active === "amount" ? amountField : active) === field || undefined}
              className="group/row flex flex-wrap justify-between gap-x-4 border-b px-3 py-2 last:border-b-0 data-active:bg-ember/35 data-active:font-semibold"
            >
              <dt className="text-muted-foreground group-data-active/row:text-foreground">{t(`source.field.${field}`)}</dt>
              <dd className="min-w-0 text-right break-all tabular-nums">
                {value === null ? t("unknown") : show(value)}
                {conflict && (
                  <span className="block font-medium text-destructive group-data-active/row:text-foreground">
                    {t("source.smsSays", { value: compared === "time" ? formatTime(conflict, locale) : show(conflict) })}
                  </span>
                )}
              </dd>
            </div>
          );
        })}
      </dl>
      {row.adds_up === false && (
        <p className="flex items-start gap-2 text-destructive">
          <TriangleAlertIcon aria-hidden className="mt-1 size-4 shrink-0" />
          {t("source.rowBreaks")}
        </p>
      )}
    </>
  );
}
