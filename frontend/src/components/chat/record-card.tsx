"use client";

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { formatDay } from "@/components/evidence/format";
import { useOpenRecord } from "@/components/evidence/record-viewer";
import { Button } from "@/components/ui/button";
import { formatTaka } from "@/lib/format";
import type { ChatRecord } from "./data";

/**
 * One cited record, with its values as Prism returned them. The officer compares these with the sentence above, then
 * opens the SMS and statement row, or for an assessment the officer console.
 */
export function RecordCard({ record, applicantId }: { record: ChatRecord; applicantId: string }) {
  const t = useTranslations("chat");
  const locale = useLocale();
  const open = useOpenRecord();
  const { event_id } = record;

  function show({ unit, value }: ChatRecord["facts"][number]) {
    if (unit === "money") return formatTaka(value, locale);
    if (unit === "date") return formatDay(value, locale);
    if (unit === "percent") return `${value}%`;
    if (unit === "code") return t.has(`values.${value}` as never) ? t(`values.${value}` as never) : value;
    return value;
  }

  return (
    <div className="space-y-2 rounded-xl border bg-card p-4">
      <p className="text-sm font-medium text-muted-foreground">{t(`kind.${record.kind}`, { id: record.id })}</p>
      <dl className="flex flex-wrap gap-x-6 gap-y-2">
        {record.facts.map((fact) => (
          <div key={fact.name}>
            <dt className="text-sm text-muted-foreground">
              {t.has(`facts.${fact.name}` as never) ? t(`facts.${fact.name}` as never) : fact.name}
            </dt>
            <dd className="font-medium break-words">{show(fact)}</dd>
          </div>
        ))}
      </dl>
      {event_id ? (
        <Button variant="outline" className="h-11 px-4" onClick={() => open(event_id)}>
          {t("openSource", { id: record.id })}
        </Button>
      ) : (
        <Link href={`/console?applicant=${applicantId}`} className="inline-flex min-h-11 items-center underline">
          {t("openAssessment")}
        </Link>
      )}
    </div>
  );
}
