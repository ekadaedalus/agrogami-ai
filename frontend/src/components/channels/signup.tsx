"use client";

import { useMutation } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState } from "react";
import { z } from "zod";
import { formatTime } from "@/components/evidence/format";
import { Panel } from "@/components/lending/parts";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";
import { CHANNELS_API } from "./data";

/** Matches src/agrogami/channels/trial.py. */
const trialSchema = z.object({ name: z.string(), key: z.string(), expires_at: z.string() });
const statusSchema = z.object({ applicants: z.array(z.string()), reads_left: z.number() });
const readSchema = z.object({ reads_left: z.number(), data: z.record(z.string(), z.unknown()) });
type Trial = z.infer<typeof trialSchema>;

const statusOf = (error: Error) => (error instanceof ApiError ? error.status : 0);

/** The key lives in this component only. It is gone when the page closes, and never goes into storage or an address. */
export function SignUp() {
  const t = useTranslations("channels.signup");
  const [confirmed, setConfirmed] = useState(false);
  const signUp = useMutation({
    mutationFn: (name: string) =>
      api(`${CHANNELS_API}/trial/signup`, trialSchema, { method: "POST", body: { name, made_up_only: true } }),
    gcTime: 0,
  });
  if (signUp.data) return <NewKey trial={signUp.data} />;
  const status = signUp.error && statusOf(signUp.error);
  return (
    <form
      className="max-w-xl space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        signUp.mutate(String(new FormData(event.currentTarget).get("name")));
      }}
    >
      <div className="space-y-2">
        <Label htmlFor="lender-name" className="text-base">
          {t("name")}
        </Label>
        <Input
          id="lender-name"
          name="name"
          required
          minLength={2}
          maxLength={80}
          autoComplete="organization"
          className="h-11"
          aria-describedby="lender-name-help sign-up-problem"
          aria-invalid={status === 422}
        />
        <p id="lender-name-help" className="text-sm text-muted-foreground">
          {t("nameHelp")}
        </p>
      </div>
      <label className="flex min-h-11 cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          required
          checked={confirmed}
          onChange={(event) => setConfirmed(event.target.checked)}
          className="mt-1 size-5 shrink-0 accent-primary"
        />
        <span>{t("confirm")}</span>
      </label>
      <p id="sign-up-problem" role="alert" className="text-destructive empty:hidden">
        {signUp.error && t(status === 422 ? "error.name" : status === 429 ? "error.limit" : "error.offline")}
      </p>
      <Button type="submit" className="h-11 px-5" disabled={signUp.isPending || !confirmed}>
        {t(signUp.isPending ? "making" : "submit")}
      </Button>
    </form>
  );
}

function NewKey({ trial }: { trial: Trial }) {
  const t = useTranslations("channels.signup");
  const locale = useLocale();
  const id = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const [copied, setCopied] = useState<boolean>();
  useEffect(() => heading.current?.focus(), []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(trial.key);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }
  return (
    <div className="max-w-3xl space-y-8">
      <section className="space-y-3 rounded-2xl border-2 border-primary bg-card p-4 sm:p-6">
        <h2 ref={heading} tabIndex={-1} className="text-xl font-semibold outline-none">
          {t("ready")}
        </h2>
        <p className="font-medium">{t("once")}</p>
        <Label htmlFor={id}>{t("key")}</Label>
        <div className="flex flex-wrap gap-2">
          <Input
            id={id}
            readOnly
            value={trial.key}
            onFocus={(event) => event.target.select()}
            className="h-11 min-w-0 flex-1 basis-64 font-mono"
          />
          <Button className="h-11 px-5" onClick={copy}>
            {t("copy")}
          </Button>
        </div>
        <p role="status" className="text-sm empty:hidden">
          {copied !== undefined && t(copied ? "copied" : "copyFailed")}
        </p>
        <p className="text-sm text-muted-foreground">
          {trial.name} · {t("ends", { date: formatTime(trial.expires_at, locale) })}
        </p>
      </section>
      <TryKey trialKey={trial.key} />
      <Panel title={t("use")} note={t("useNote")}>
        <pre lang="en" className="overflow-x-auto rounded-xl bg-secondary p-4 text-sm">
          {`GET ${CHANNELS_API}/trial\nGET ${CHANNELS_API}/trial/applicants/{applicant_id}/{section}\nX-Agrogami-Token: agl_…`}
        </pre>
      </Panel>
    </div>
  );
}

function TryKey({ trialKey }: { trialKey: string }) {
  const t = useTranslations("channels.signup");
  const read = useMutation({
    mutationFn: async () => {
      const status = await api(`${CHANNELS_API}/trial`, statusSchema, { token: trialKey });
      const first = status.applicants.at(0);
      if (first === undefined) return null;
      return api(`${CHANNELS_API}/trial/applicants/${first}/summary`, readSchema, { token: trialKey });
    },
    gcTime: 0,
  });
  const status = read.error && statusOf(read.error);
  return (
    <Panel title={t("try")} note={t("tryNote")}>
      <Button variant="outline" className="h-11 px-4" disabled={read.isPending} onClick={() => read.mutate()}>
        {t("tryButton")}
      </Button>
      {read.error && (
        <p role="alert" className="text-destructive">
          {t(status === 429 ? "error.reads" : status === 401 ? "error.key" : "error.offline")}
        </p>
      )}
      {read.data === null && <p role="status">{t("none")}</p>}
      {read.data && (
        <div className="space-y-2">
          <p role="status" className="font-medium">
            {t("result", { left: String(read.data.reads_left) })}
          </p>
          <pre lang="en" className="overflow-x-auto rounded-xl bg-secondary p-4 text-sm">
            {JSON.stringify(read.data.data, null, 2)}
          </pre>
        </div>
      )}
    </Panel>
  );
}
