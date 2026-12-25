"use client";

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState } from "react";
import { useApplicantName } from "@/components/evidence/applicant-page";
import { QueryState } from "@/components/evidence/query-state";
import { RecordViewer } from "@/components/evidence/record-viewer";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import { type Answer, useAsk, useChatStart } from "./data";
import { RecordCard } from "./record-card";

const EXAMPLES = ["score", "received", "cashOut", "reversed"] as const;
const MAX_LENGTH = 400;

export function Chat() {
  const t = useTranslations("chat");
  const name = useApplicantName();
  const query = useChatStart();
  const [asked, setAsked] = useState<string | null>(null);
  const id = useId();
  // Local demo mode opens other pages without a code. This one always needs it, because Prism is given the officer's own.
  if (query.error instanceof ApiError && query.error.status === 401) return <p role="alert">{t("needsCode")}</p>;
  return (
    <QueryState query={query}>
      {(start) => {
        const chosen = start.applicants.find((item) => item.applicant_id === asked) ?? start.applicants[0];
        if (!chosen) return <p>{t("noApplicants")}</p>;
        return (
          <div className="max-w-3xl space-y-8">
            <div className="space-y-2">
              <p>{t("intro")}</p>
              <p className="border-l-4 border-ember pl-4">{t("privacy")}</p>
              {!start.ai_ready && <p className="font-medium">{t("noAi.no_key")}</p>}
            </div>
            <div className="max-w-md space-y-1">
              <label htmlFor={id} className="font-medium">
                {t("applicant")}
              </label>
              <select
                id={id}
                value={chosen.applicant_id}
                onChange={(event) => setAsked(event.target.value)}
                className="h-12 w-full rounded-lg border border-input bg-card px-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
              >
                {start.applicants.map((item) => (
                  <option key={item.applicant_id} value={item.applicant_id}>
                    {name(item)}
                  </option>
                ))}
              </select>
            </div>
            <RecordViewer key={chosen.applicant_id} applicantId={chosen.applicant_id}>
              <Conversation applicantId={chosen.applicant_id} perMinute={start.questions_per_minute} />
            </RecordViewer>
          </div>
        );
      }}
    </QueryState>
  );
}

function Conversation({ applicantId, perMinute }: { applicantId: string; perMinute: number }) {
  const t = useTranslations("chat");
  const ask = useAsk(applicantId);
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<{ question: string; answer: Answer }[]>([]);
  const id = useId();
  const newest = useRef<HTMLElement>(null);
  const alert = useRef<HTMLParagraphElement>(null);

  // To the question while it loads, then to its answer. A question that failed goes back to the form with the reason.
  useEffect(() => {
    if (ask.isError) alert.current?.scrollIntoView({ block: "center" });
    else newest.current?.scrollIntoView({ block: "start" });
  }, [ask.isPending, ask.isError, turns.length]);

  function send(question: string) {
    const trimmed = question.trim();
    if (trimmed.length < 2 || ask.isPending) return;
    ask.mutate(trimmed, {
      onSuccess: (answer) => {
        setTurns((earlier) => [...earlier, { question: trimmed, answer }]);
        setText("");
      },
    });
  }

  const status = ask.error instanceof ApiError ? ask.error.status : 0;
  const problem =
    status === 429 ? "tooMany" : status === 422 ? "personal" : status === 401 || status === 403 ? "refused" : "offline";
  return (
    <div className="space-y-8">
      <div className="space-y-2">
        <h2 className="font-medium">{t("examples.title")}</h2>
        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((example) => (
            <Button
              key={example}
              variant="outline"
              className="h-auto min-h-11 px-4 py-2 text-left whitespace-normal"
              disabled={ask.isPending}
              onClick={() => send(t(`examples.${example}`))}
            >
              {t(`examples.${example}`)}
            </Button>
          ))}
        </div>
      </div>
      <div aria-live="polite" aria-busy={ask.isPending} className="space-y-8">
        {turns.map((turn, index) => (
          <section
            key={index}
            ref={!ask.isPending && index === turns.length - 1 ? newest : undefined}
            className="scroll-mt-28 space-y-4 border-t pt-6"
          >
            <h2 className="text-lg font-semibold break-words">{turn.question}</h2>
            <AnswerView answer={turn.answer} applicantId={applicantId} />
          </section>
        ))}
        {ask.isPending && (
          <section ref={newest} className="scroll-mt-28 space-y-4 border-t pt-6">
            <h2 className="text-lg font-semibold break-words">{ask.variables}</h2>
            <p className="text-muted-foreground">{t("waiting")}</p>
            <Skeleton aria-hidden className="h-24 w-full" />
          </section>
        )}
      </div>
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault();
          send(text);
        }}
      >
        <label htmlFor={id} className="font-medium">
          {t("question")}
        </label>
        <Textarea
          id={id}
          value={text}
          maxLength={MAX_LENGTH}
          onChange={(event) => setText(event.target.value)}
          aria-describedby={`${id}-help ${id}-problem`}
          className="bg-card md:text-base"
        />
        <p id={`${id}-help`} className="text-sm text-muted-foreground">
          {t("help", { count: perMinute })}
        </p>
        <p ref={alert} id={`${id}-problem`} role="alert" className="text-destructive empty:hidden">
          {ask.isError && t(`problem.${problem}`)}
        </p>
        <Button type="submit" className="h-11 px-5" disabled={ask.isPending || text.trim().length < 2}>
          {t("ask")}
        </Button>
      </form>
    </div>
  );
}

export function AnswerView({ answer, applicantId }: { answer: Answer; applicantId: string }) {
  const t = useTranslations("chat");
  const locale = useLocale();
  const { withheld } = answer;
  const cited = new Set(answer.statements.flatMap((statement) => statement.citations));
  const list = new Intl.ListFormat(locale, { type: "conjunction" });
  return (
    <div className="space-y-4">
      {withheld && (
        <div className="space-y-2 rounded-xl bg-ember/15 p-4">
          <p className="font-semibold">{t("withheld.title")}</p>
          <p>{t("withheld.why", { reasons: list.format(withheld.why.map((reason) => t(`withheld.${reason}`))) })}</p>
          {withheld.covered_days !== null && <p>{t("withheld.days", { count: withheld.covered_days })}</p>}
          <Link href={`/next-steps?applicant=${applicantId}`} className="inline-flex min-h-11 items-center underline">
            {t("withheld.next")}
          </Link>
        </div>
      )}
      {answer.no_ai && (
        <div className="space-y-1 border-l-4 border-ember pl-4">
          <p className="font-medium">{t(`noAi.${answer.no_ai}`)}</p>
          <p>{answer.match_count > 0 ? t("matched", { count: answer.match_count }) : t("noMatch")}</p>
        </div>
      )}
      {/* A withheld score already says why there is no answer. */}
      {answer.outcome && answer.outcome !== "answered" && !(withheld && answer.outcome === "not_in_records") && <p>{t(`outcome.${answer.outcome}`)}</p>}
      {answer.statements.length > 0 && (
        <>
          <p className="text-sm text-muted-foreground">{t("written")}</p>
          <ul className="space-y-5">
            {answer.statements.map((statement, index) => (
              <li key={index} className="space-y-2">
                <p className="text-lg">{statement.text}</p>
                {statement.citations.map((citation) => {
                  const record = answer.records.find((item) => item.id === citation);
                  return record && <RecordCard key={citation} record={record} applicantId={applicantId} />;
                })}
              </li>
            ))}
          </ul>
        </>
      )}
      {answer.records
        .filter((record) => !cited.has(record.id))
        .map((record) => (
          <RecordCard key={record.id} record={record} applicantId={applicantId} />
        ))}
      {answer.left_out > 0 && <p className="text-sm text-muted-foreground">{t("leftOut", { count: answer.left_out })}</p>}
    </div>
  );
}
