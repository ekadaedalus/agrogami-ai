"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useAccessCode } from "@/components/lending/access";
import { Panel } from "@/components/lending/parts";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/lib/api";
import { CHANNELS_API, checkSms, checkStatement, type Report, sampleStatement, samplesSchema } from "./data";
import { ReportView } from "./report";

/** Wrap this in <AccessGate>. gcTime 0: the browser forgets the evidence and the answer when the page closes. */
export function AddEvidence() {
  return (
    <div className="max-w-4xl space-y-10">
      <StatementCheck />
      <SmsCheck />
    </div>
  );
}

function StatementCheck() {
  const t = useTranslations("channels.evidence");
  const code = useAccessCode() ?? "";
  const check = useMutation({
    mutationFn: async (file: () => Blob | Promise<Blob>) => checkStatement(await file(), code),
    gcTime: 0,
  });
  return (
    <Panel title={t("pdf.title")}>
      <div className="space-y-2">
        <Label htmlFor="statement-file" className="text-base">
          {t("pdf.label")}
        </Label>
        <Input
          id="statement-file"
          type="file"
          accept="application/pdf,.pdf"
          className="h-11 max-w-md py-2"
          aria-describedby="statement-limits"
          disabled={check.isPending}
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) check.mutate(() => file);
            event.target.value = ""; // so the same file can be chosen again after a mistake
          }}
        />
        <p id="statement-limits" className="text-sm text-muted-foreground">
          {t("pdf.limits")}
        </p>
      </div>
      <div className="space-y-2">
        <p>{t("pdf.try")}</p>
        <div className="flex flex-wrap items-center gap-2">
          {(["matches", "changed"] as const).map((id) => (
            <Button
              key={id}
              variant="outline"
              className="h-11 px-4"
              disabled={check.isPending}
              onClick={() => check.mutate(() => sampleStatement(id === "matches" ? "statement" : "statement-changed"))}
            >
              {t(`pdf.${id}`)}
            </Button>
          ))}
          <a
            href={`${CHANNELS_API}/samples/statement.pdf`}
            download
            className="inline-flex min-h-11 items-center px-2 text-primary underline underline-offset-4"
          >
            {t("pdf.download")}
          </a>
        </div>
      </div>
      <Result check={check} pdf />
    </Panel>
  );
}

function SmsCheck() {
  const t = useTranslations("channels.evidence");
  const sample = useTranslations("channels.sample");
  const code = useAccessCode() ?? "";
  const [text, setText] = useState("");
  const check = useMutation({ mutationFn: (value: string) => checkSms(value, code), gcTime: 0 });
  const samples = useQuery({
    queryKey: ["channels", "sms-samples"],
    queryFn: ({ signal }) => api(`${CHANNELS_API}/samples/sms`, samplesSchema, { signal }),
    staleTime: Infinity,
  });
  const change = (value: string) => {
    setText(value);
    check.reset(); // an answer must never stand under a different text
  };
  return (
    <Panel title={t("sms.title")}>
      <form
        className="space-y-2"
        onSubmit={(event) => {
          event.preventDefault();
          check.mutate(text);
        }}
      >
        <Label htmlFor="sms-text" className="text-base">
          {t("sms.label")}
        </Label>
        <Textarea
          id="sms-text"
          value={text}
          onChange={(event) => change(event.target.value)}
          rows={6}
          maxLength={10_000}
          autoComplete="off"
          spellCheck={false}
          aria-describedby="sms-limits"
        />
        <p id="sms-limits" className="text-sm text-muted-foreground">
          {t("sms.limits")}
        </p>
        <Button type="submit" className="h-11 px-5" disabled={check.isPending || text.trim() === ""}>
          {t("sms.check")}
        </Button>
      </form>
      {samples.data && (
        <div className="space-y-2">
          <p>{t("sms.try")}</p>
          <div className="flex flex-wrap gap-2">
            {samples.data.map(({ id, messages }) => (
              <Button key={id} variant="outline" className="h-11 px-4" onClick={() => change(messages.join("\n"))}>
                {sample(id)}
              </Button>
            ))}
          </div>
        </div>
      )}
      <Result check={check} />
    </Panel>
  );
}

type Check = { isPending: boolean; error: Error | null; data: Report | undefined };

function Result({ check, pdf = false }: { check: Check; pdf?: boolean }) {
  const t = useTranslations("channels.evidence");
  if (check.isPending) return <p role="status">{t("checking")}</p>;
  if (check.error)
    return (
      <p role="alert" className="max-w-prose border-l-4 border-destructive pl-4">
        {t(`error.${reason(check.error, pdf)}`)}
      </p>
    );
  return check.data ? <ReportView report={check.data} /> : null;
}

function reason(error: Error, pdf: boolean) {
  const status = error instanceof ApiError ? error.status : 0;
  if (status === 401) return "signedOut";
  if (status === 413 || status === 422) return pdf ? (status === 413 ? "size" : "unreadable") : "text";
  return status === 415 ? "type" : status === 423 ? "locked" : "offline";
}
