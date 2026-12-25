"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { CircleAlertIcon, CircleCheckIcon, CircleHelpIcon, CircleXIcon, ClockIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { z } from "zod";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { verificationSchema } from "./data";
import { DateText, Loading, Panel, Problem } from "./parts";

const fileSchema = z.object({ passport: z.string().max(400), content: z.looseObject({}) });
const ICONS = {
  valid: CircleCheckIcon,
  expired: ClockIcon,
  revoked: CircleXIcon,
  changed: CircleAlertIcon,
  unconfirmed: CircleHelpIcon,
};

/** Public: works without an access code. The server answers with a status and dates, so nothing private can show. */
const check = (token: string, content?: string) =>
  api("/api/v1/lending/passports/verify", verificationSchema, { method: "POST", body: { token, content } });

export function VerifyPassport({ token }: { token?: string }) {
  const t = useTranslations("lending.verify");
  const scanned = useQuery({
    queryKey: ["lending-verify", token],
    queryFn: () => check(token!),
    enabled: token !== undefined,
    retry: false,
  });
  const [unreadable, setUnreadable] = useState(false);
  const file = useMutation({ mutationFn: (input: { token: string; content: string }) => check(input.token, input.content) });

  async function choose(event: React.ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0];
    if (!chosen) return;
    file.reset();
    setUnreadable(false);
    try {
      const parsed = fileSchema.parse(JSON.parse(await chosen.text()));
      // With a scanned QR, the file must match that QR and not just the token written inside the file.
      file.mutate({ token: token ?? parsed.passport, content: JSON.stringify(parsed.content) });
    } catch {
      setUnreadable(true);
    }
  }

  const result = file.data ?? scanned.data;
  const Icon = result && ICONS[result.status];
  return (
    <div className="max-w-2xl space-y-8">
      <div aria-live="polite">
        {token === undefined && !result && <p>{t("noToken")}</p>}
        {token !== undefined && scanned.isPending && <Loading />}
        {scanned.isError && !result && <Problem error={scanned.error} retry={scanned.refetch} />}
        {result && Icon && (
          <div
            data-status={result.status}
            className={
              result.status === "valid"
                ? "space-y-3 rounded-xl border-2 border-chart-3 bg-card p-6"
                : "space-y-3 rounded-xl border-2 border-destructive bg-card p-6"
            }
          >
            <h2 className="flex items-center gap-3 text-2xl font-semibold">
              <Icon aria-hidden className={result.status === "valid" ? "size-8 text-chart-3" : "size-8 text-destructive"} />
              {t(`status.${result.status}`)}
            </h2>
            <p>{result.changed ? t(`changed.${result.changed}`) : t(`about.${result.status}`)}</p>
            {result.issued_at && (
              <p>
                {t("issued")} <DateText value={result.issued_at} time />
              </p>
            )}
            {result.expires_at && (
              <p>
                {t("expires")} <DateText value={result.expires_at} time />
              </p>
            )}
            {result.status === "valid" && <p>{result.file_checked ? t("fileMatches") : t("fileNotChecked")}</p>}
          </div>
        )}
      </div>
      <p className="text-muted-foreground">{t("privacy")}</p>
      <Panel title={t("fileTitle")} note={t("fileNote")}>
        <Label htmlFor="passport-file">{t("fileLabel")}</Label>
        <Input id="passport-file" type="file" accept="application/json,.json" className="h-11 py-2" onChange={choose} />
        {unreadable && <p role="alert" className="text-destructive">{t("fileUnreadable")}</p>}
        {file.isError && <Problem error={file.error} />}
      </Panel>
    </div>
  );
}
