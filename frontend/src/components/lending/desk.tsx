"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useEffectEvent, useId, useRef, useState } from "react";
import { ReasonList } from "@/components/demo/reasons";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { AccessGate, useAccessCode } from "./access";
import {
  briefSchema,
  casesSchema,
  deskSchema,
  entrySchema,
  ITEMS,
  lendingKey,
  useLending,
  useLendingPost,
  type Brief,
  type Desk,
} from "./data";
import {
  AccessLog,
  ApplicantName,
  AssessmentLine,
  Choice,
  Choices,
  DateText,
  Loading,
  Money,
  Panel,
  Problem,
} from "./parts";
import { Fact } from "./passport";

const SHOWN_TRANSACTIONS = 8;
const REASONS = ["LATE_VERIFIED_BILLS", "LOWER_TAIL_LIQUIDITY", "INSUFFICIENT_EVIDENCE"] as const;

export function LenderDesk() {
  return (
    <AccessGate>
      <DeskHome />
    </AccessGate>
  );
}

function DeskHome() {
  const t = useTranslations("lending");
  const desk = useLending("/api/v1/lending/desk/session", deskSchema);
  const cases = useLending("/api/v1/lending/desk/cases", casesSchema);
  const [open, setOpen] = useState<string>();
  const opened = useRef<HTMLDivElement>(null);
  if (desk.isPending || cases.isPending) return <Loading />;
  if (desk.isError) return <Problem error={desk.error} retry={desk.refetch} />;
  if (cases.isError) return <Problem error={cases.error} retry={cases.refetch} />;
  return (
    <div className="space-y-8">
      <div>
        <p className="text-lg font-semibold">
          {desk.data.lender_name} · {t(`roles.${desk.data.role}.name`)}
        </p>
        <p className="text-muted-foreground">{t(`roles.${desk.data.role}.about`)}</p>
      </div>
      <Panel title={t("desk.cases")}>
        {cases.data.length === 0 && <p>{t("noApplicants")}</p>}
        <ul className="space-y-2">
          {cases.data.map((item) => (
            <li
              key={item.applicant_id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card p-4"
            >
              <div>
                <p className="font-medium">
                  <ApplicantName id={item.applicant_id} label={item.label} />
                </p>
                <p className="text-sm text-muted-foreground">
                  {item.expires_at
                    ? t.rich("share.until", { date: () => <DateText value={item.expires_at!} time /> })
                    : t(`caseState.${item.state}`)}
                </p>
              </div>
              {item.state === "active" ? (
                <Button
                  className="h-11 px-4"
                  aria-pressed={open === item.applicant_id}
                  onClick={() => {
                    setOpen(item.applicant_id);
                    if (open === item.applicant_id) opened.current?.scrollIntoView({ block: "start" });
                  }}
                >
                  {t("desk.open")}
                </Button>
              ) : (
                <Link href="/share" className="inline-flex min-h-11 items-center underline underline-offset-4">
                  {t("desk.askToShare")}
                </Link>
              )}
            </li>
          ))}
        </ul>
      </Panel>
      <div ref={opened} className="scroll-mt-28">
        {open && <Case key={open} applicantId={open} desk={desk.data} onReady={() => opened.current?.scrollIntoView({ block: "start" })} />}
      </div>
    </div>
  );
}

function Case({ applicantId, desk, onReady }: { applicantId: string; desk: Desk; onReady: () => void }) {
  const brief = useLending(`/api/v1/lending/desk/cases/${applicantId}`, briefSchema);
  const ready = useEffectEvent(onReady);
  // Once for the loading message, and again when the application takes its place and the page is long enough to scroll.
  useEffect(() => {
    ready();
  }, [brief.isPending]);
  if (brief.isPending) return <Loading />;
  if (brief.isError) return <Problem error={brief.error} retry={brief.refetch} />;
  return <CaseBrief brief={brief.data} desk={desk} />;
}

export function CaseBrief({ brief, desk }: { brief: Brief; desk: Desk }) {
  const t = useTranslations("lending");
  const { summary, assessment, reasons, transactions } = brief.sections;
  return (
    <article className="space-y-8">
      <section className="space-y-5 rounded-xl border-2 border-primary bg-card p-5 sm:p-6">
        <div>
          <h2 className="text-xl font-semibold">
            <ApplicantName id={brief.applicant_id} label={brief.label} />
          </h2>
          <p className="text-sm text-muted-foreground">{t("desk.briefNote")}</p>
        </div>
        {assessment ? <AssessmentLine assessment={assessment} /> : <NotShared section="assessment" />}
        {summary ? (
          <>
            <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2 xl:grid-cols-4">
              <Fact name={t("facts.in")}>
                <Money value={summary.money_in} />
              </Fact>
              <Fact name={t("facts.out")}>
                <Money value={summary.money_out} />
              </Fact>
              <Fact name={t("facts.lowest")}>
                <Money value={summary.lowest_balance} />
              </Fact>
              <Fact name={t("facts.days")}>
                {summary.days_covered === null
                  ? t("unknown")
                  : t("facts.dayCount", {
                      covered: String(summary.days_covered),
                      total: String(summary.window_days),
                    })}
              </Fact>
            </dl>
            {summary.window_days !== null && (
              <p className="text-sm text-muted-foreground">
                {t(summary.totals_complete ? "facts.complete" : "facts.partial", { days: String(summary.window_days) })}
              </p>
            )}
            <div>
              <h3 className="font-semibold">{t("desk.checkFirst")}</h3>
              {summary.checks.length === 0 ? (
                <p>{t("desk.nothingMissing")}</p>
              ) : (
                <ul className="list-disc space-y-1 pl-5">
                  {summary.checks.map((check) => (
                    <li key={check}>{t(`checks.${check}`)}</li>
                  ))}
                </ul>
              )}
            </div>
          </>
        ) : (
          <NotShared section="summary" />
        )}
      </section>

      {desk.can.length === 0 ? (
        <p className="border-l-4 border-ember pl-4 font-medium">{t("desk.readOnly")}</p>
      ) : (
        <div className="grid gap-8 xl:grid-cols-2">
          <RequestForm applicantId={brief.applicant_id} />
          <NoteForm applicantId={brief.applicant_id} canDecide={desk.can.includes("decision")} />
        </div>
      )}

      <Panel title={t("desk.history")}>
        {brief.entries.length === 0 && <p className="text-muted-foreground">{t("desk.noHistory")}</p>}
        <ul className="space-y-3">
          {brief.entries.map((entry) => (
            <li key={entry.entry_id} className="rounded-lg border bg-card p-4">
              <p className="font-medium">{t(`entryKind.${entry.kind}`)}</p>
              {entry.items.length > 0 && <p>{entry.items.map((item) => t(`items.${item}`)).join(", ")}</p>}
              {entry.text && <p className="whitespace-pre-wrap">{entry.text}</p>}
              <p className="text-sm text-muted-foreground">
                {t(`roles.${entry.author_role}.name`)} ({entry.author_name}) · <DateText value={entry.created_at} time />
              </p>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title={t("sections.reasons.name")}>
        {!reasons && <NotShared section="reasons" />}
        {reasons?.reasons.length === 0 && reasons.measures.length === 0 && <p className="text-muted-foreground">{t("desk.noReasons")}</p>}
        <ul className="list-disc space-y-1 pl-5">
          {reasons?.reasons.map(({ code, description }) => {
            const known = REASONS.find((reason) => reason === code);
            return <li key={code}>{known ? t(`reasonCodes.${known}`) : description}</li>;
          })}
        </ul>
        {reasons && reasons.window_days !== null && reasons.measures.length > 0 && (
          <ReasonList reasons={reasons.measures} days={reasons.window_days} />
        )}
      </Panel>

      <Panel title={t("sections.transactions.name")}>
        {!transactions && <NotShared section="transactions" />}
        {transactions && (
          <>
            <p className="text-muted-foreground">
              {t("desk.transactionCount", {
                shown: String(Math.min(SHOWN_TRANSACTIONS, transactions.events.length)),
                total: String(transactions.events.length),
              })}
            </p>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("desk.date")}</TableHead>
                  <TableHead>{t("desk.direction")}</TableHead>
                  <TableHead className="text-right">{t("desk.amount")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {transactions.events.slice(0, SHOWN_TRANSACTIONS).map((event) => (
                  <TableRow key={event.event_id}>
                    <TableCell>
                      <DateText value={event.event_timestamp} />
                    </TableCell>
                    <TableCell>{t(`directions.${event.direction}`)}</TableCell>
                    <TableCell className="text-right">
                      <Money value={event.amount} />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </>
        )}
      </Panel>

      {brief.accesses && (
        <Panel title={t("log.title")}>
          <AccessLog accesses={brief.accesses} />
        </Panel>
      )}
    </article>
  );
}

function NotShared({ section }: { section: "summary" | "assessment" | "reasons" | "transactions" }) {
  const t = useTranslations("lending");
  return <p className="text-muted-foreground">{t("desk.notShared", { section: t(`sections.${section}.name`) })}</p>;
}

/** Adds the saved entry to the open case. Reading the case again would log one more access. */
function useEntry(applicantId: string) {
  const code = useAccessCode();
  const client = useQueryClient();
  const post = useLendingPost(entrySchema);
  const path = `/api/v1/lending/desk/cases/${applicantId}` as const;
  return {
    ...post,
    save: (body: object, done: () => void) =>
      post.mutate(
        { path: `${path}/entries`, body },
        {
          onSuccess: (entry) => {
            client.setQueryData<Brief>(lendingKey(code, path), (old) => old && { ...old, entries: [entry, ...old.entries] });
            done();
          },
        },
      ),
  };
}

function RequestForm({ applicantId }: { applicantId: string }) {
  const t = useTranslations("lending");
  const entry = useEntry(applicantId);
  const id = useId();
  const [items, setItems] = useState<string[]>([]);
  const [text, setText] = useState("");
  return (
    <Panel title={t("desk.request")} note={t("desk.requestNote")}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          entry.save({ kind: "request", items, text }, () => {
            setItems([]);
            setText("");
          });
        }}
      >
        <Choices legend={t("desk.requestWhat")}>
          {ITEMS.map((item) => (
            <Choice
              key={item}
              type="checkbox"
              checked={items.includes(item)}
              onChange={(event) =>
                setItems(event.target.checked ? [...items, item] : items.filter((other) => other !== item))
              }
            >
              {t(`items.${item}`)}
            </Choice>
          ))}
        </Choices>
        <Label htmlFor={id}>{t("desk.message")}</Label>
        <Textarea id={id} value={text} maxLength={2000} onChange={(event) => setText(event.target.value)} />
        {entry.isError && <Problem error={entry.error} />}
        <Button type="submit" className="h-11 px-5" disabled={items.length === 0 || entry.isPending}>
          {t("desk.send")}
        </Button>
        <p role="status">{entry.isSuccess && t("desk.sent")}</p>
      </form>
    </Panel>
  );
}

function NoteForm({ applicantId, canDecide }: { applicantId: string; canDecide: boolean }) {
  const t = useTranslations("lending");
  const entry = useEntry(applicantId);
  const id = useId();
  const [kind, setKind] = useState<"note" | "decision">("note");
  const [text, setText] = useState("");
  return (
    <Panel title={t("desk.note")} note={t("desk.noteNote")}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          entry.save({ kind, text }, () => setText(""));
        }}
      >
        {canDecide && (
          <Choices legend={t("desk.noteKind")}>
            {(["note", "decision"] as const).map((option) => (
              <Choice key={option} type="radio" name={id} checked={kind === option} onChange={() => setKind(option)}>
                {t(`entryKind.${option}`)}
              </Choice>
            ))}
          </Choices>
        )}
        <Label htmlFor={`${id}-text`}>{t("desk.noteText")}</Label>
        <Textarea
          id={`${id}-text`}
          value={text}
          maxLength={2000}
          className="min-h-24"
          onChange={(event) => setText(event.target.value)}
        />
        {entry.isError && <Problem error={entry.error} />}
        <Button type="submit" className="h-11 px-5" disabled={!text.trim() || entry.isPending}>
          {t("desk.save")}
        </Button>
        <p role="status">{entry.isSuccess && t("desk.saved")}</p>
      </form>
    </Panel>
  );
}
