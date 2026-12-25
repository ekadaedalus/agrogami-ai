"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckIcon, TriangleAlertIcon } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useId, useState } from "react";
import { z } from "zod";
import { formatTime } from "@/components/evidence/format";
import { useAccessCode } from "@/components/lending/access";
import { useTransactionType } from "@/components/transaction-type";
import { Button } from "@/components/ui/button";
import { api, ApiError } from "@/lib/api";
import { formatTaka } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Matches RealRecordsResponse in src/agrogami/trust/real_records.py. The server has no unmasked text to send. */
const Party = z.object({ kind: z.enum(["person", "shop", "bank", "own", "hidden"]), number: z.number().nullable() });
const Message = z.object({
  time: z.string(),
  text: z.string(),
  differs: z.array(z.enum(["amount", "fee", "balance", "time"])).nullable(),
});
const Row = z.object({
  time: z.string(),
  label: z.string(),
  party: Party.nullable(),
  money_out: z.string().nullable(),
  money_in: z.string().nullable(),
  fee: z.string().nullable(),
  balance: z.string(),
});
const Entry = z.object({ messages: z.array(Message), row: Row.nullable() });
const Response = z.object({
  published: z.boolean(),
  records: z
    .object({
      generated_at: z.string(),
      left_out: z.object({ codes: z.number(), messages: z.number(), rows: z.number() }),
      entries: z.array(Entry),
    })
    .nullable(),
});
export type RealEntry = z.infer<typeof Entry>;
type Records = NonNullable<z.infer<typeof Response>["records"]>;

const PAGE = 20;
const differs = (entry: RealEntry) => entry.messages.some((message) => message.differs !== null && message.differs.length > 0);
const FILTERS = {
  all: () => true,
  matched: (entry: RealEntry) => entry.messages.length > 0 && entry.row !== null,
  smsOnly: (entry: RealEntry) => entry.row === null,
  statementOnly: (entry: RealEntry) => entry.messages.length === 0,
  differ: differs,
};
type Filter = keyof typeof FILTERS;

export function RealRecords() {
  const t = useTranslations("trust.realRecords");
  const code = useAccessCode();
  const { data, error, refetch } = useQuery({
    queryKey: ["trust", "real-records", code],
    queryFn: ({ signal }) => api("/api/v1/trust/real-records", Response, { token: code || undefined, signal }),
    refetchOnWindowFocus: false, // each read is written to the access log
    retry: false,
  });
  if (error) {
    const status = error instanceof ApiError ? error.status : 0;
    return (
      <div role="alert" className="space-y-3 border-l-4 border-ember pl-4">
        <p>{t(status === 401 || status === 403 ? "adminOnly" : status === 503 ? "invalid" : "failed")}</p>
        {status !== 401 && status !== 403 && (
          <Button variant="outline" className="h-11 px-4" onClick={() => refetch()}>
            {t("retry")}
          </Button>
        )}
      </div>
    );
  }
  if (!data) return <p role="status">{t("loading")}</p>;
  if (!data.records)
    return (
      <div className="border-l-4 border-ember pl-4">
        <p className="text-lg font-medium">{t("off")}</p>
        <p className="text-muted-foreground">{t("offHelp")}</p>
      </div>
    );
  return <Records records={data.records} />;
}

function Records({ records }: { records: Records }) {
  const t = useTranslations("trust.realRecords");
  const locale = useLocale();
  const id = useId();
  const [filter, setFilter] = useState<Filter>("all");
  const [shown, setShown] = useState(PAGE);
  const { entries, left_out } = records;
  const messages = entries.flatMap((entry) => entry.messages);
  const counts = {
    messages: messages.length,
    rows: entries.filter((entry) => entry.row !== null).length,
    matched: messages.filter((message) => message.differs !== null).length,
    differ: messages.filter((message) => message.differs?.length).length,
  };
  const chosen = entries.filter(FILTERS[filter]);
  return (
    <div className="space-y-6">
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {(Object.keys(counts) as (keyof typeof counts)[]).map((name) => (
          <div key={name}>
            <dt className="text-sm text-muted-foreground">{t(`counts.${name}`)}</dt>
            <dd className="text-2xl font-semibold tabular-nums">{counts[name]}</dd>
          </div>
        ))}
      </dl>
      <div className="space-y-1 text-sm text-muted-foreground">
        <p>{t("leftOut", left_out)}</p>
        <p>{t("made", { date: formatTime(records.generated_at, locale) })}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={id}>{t("filter")}</label>
        <select
          id={id}
          value={filter}
          onChange={(event) => {
            setFilter(event.target.value as Filter);
            setShown(PAGE);
          }}
          className="h-11 min-w-0 rounded-lg border border-input bg-card px-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 max-sm:flex-1"
        >
          {(Object.keys(FILTERS) as Filter[]).map((name) => (
            <option key={name} value={name}>
              {t(`filters.${name}`)}
            </option>
          ))}
        </select>
      </div>
      {chosen.length === 0 && <p>{t("nothing")}</p>}
      <ul className="divide-y border-y">
        {chosen.slice(0, shown).map((entry, index) => (
          <li key={index} className="grid gap-4 py-5 sm:grid-cols-2">
            <Messages entry={entry} />
            <StatementRow row={entry.row} />
          </li>
        ))}
      </ul>
      {chosen.length > shown && (
        <Button variant="outline" className="h-11 px-4" onClick={() => setShown(shown + PAGE * 2)}>
          {t("more", { count: chosen.length - shown })}
        </Button>
      )}
    </div>
  );
}

function Messages({ entry }: { entry: RealEntry }) {
  const t = useTranslations("trust.realRecords");
  const locale = useLocale();
  return (
    <div className="min-w-0 space-y-3">
      <p className="font-semibold">{t("sms")}</p>
      {entry.messages.length === 0 && <p className="text-muted-foreground">{t("noSms")}</p>}
      {entry.messages.map((message, index) => (
        <div key={index} className="space-y-1">
          <p lang="en" className="rounded-2xl rounded-tl-sm bg-secondary px-4 py-3 break-words">
            {message.text}
          </p>
          <p className="text-sm text-muted-foreground">{formatTime(message.time, locale)}</p>
          {message.differs && <Match fields={message.differs} />}
        </div>
      ))}
    </div>
  );
}

function Match({ fields }: { fields: NonNullable<RealEntry["messages"][number]["differs"]> }) {
  const t = useTranslations("trust.realRecords");
  const same = fields.length === 0;
  const Icon = same ? CheckIcon : TriangleAlertIcon;
  return (
    <p className={cn("flex items-start gap-2 text-sm font-medium", !same && "text-destructive")}>
      <Icon aria-hidden className="mt-0.5 size-4 shrink-0" />
      {same ? t("agrees") : t("differs", { fields: fields.map((field) => t(`fields.${field}`)).join(", ") })}
    </p>
  );
}

function StatementRow({ row }: { row: RealEntry["row"] }) {
  const t = useTranslations("trust.realRecords");
  const locale = useLocale();
  const type = useTransactionType();
  const money = (value: string | null) => (value === null ? t("unknown") : formatTaka(value, locale));
  return (
    <div className="min-w-0 space-y-3">
      <p className="font-semibold">{t("statement")}</p>
      {row === null ? (
        <p className="text-muted-foreground">{t("noRow")}</p>
      ) : (
        <dl className="overflow-hidden rounded-xl border bg-card">
          {[
            [t("row.time"), formatTime(row.time, locale)],
            [t("row.type"), type(row.label)],
            [t("row.party"), row.party ? t(`party.${row.party.kind}`, { number: String(row.party.number) }) : t("unknown")],
            row.money_out !== null ? [t("row.out"), money(row.money_out)] : [t("row.in"), money(row.money_in)],
            [t("row.fee"), money(row.fee)],
            [t("row.balance"), money(row.balance)],
          ].map(([name, value]) => (
            <div key={name} className="flex flex-wrap justify-between gap-x-4 border-b px-3 py-2 last:border-b-0">
              <dt className="text-muted-foreground">{name}</dt>
              <dd className="tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
