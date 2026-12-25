"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { AccessGate } from "./access";
import { passportSchema, useLending, useLendingPost, type Passport } from "./data";
import { ApplicantPicker, AssessmentLine, DateText, Days, Loading, Money, Panel, Problem } from "./parts";

export function PassportPage() {
  const t = useTranslations("lending.passport");
  return (
    <div className="space-y-8">
      <p>
        <Link href="/passport/verify" className="inline-flex min-h-11 items-center font-medium underline underline-offset-4">
          {t("checkOne")}
        </Link>
      </p>
      <AccessGate>
        <ApplicantPicker>{(id) => <Passports applicantId={id} />}</ApplicantPicker>
      </AccessGate>
    </div>
  );
}

function Passports({ applicantId }: { applicantId: string }) {
  const t = useTranslations("lending");
  const path = `/api/v1/lending/applicants/${applicantId}/passports` as const;
  const passports = useLending(path, z.array(passportSchema));
  const issue = useLendingPost(passportSchema, [path]);
  const revoke = useLendingPost(passportSchema, [path]);
  const [days, setDays] = useState(30);
  const current = passports.data?.find((passport) => passport.status === "valid");
  const others = passports.data?.filter((passport) => passport !== current) ?? [];
  return (
    <>
      {passports.isPending && <Loading />}
      {passports.isError && <Problem error={passports.error} retry={passports.refetch} />}
      {current && (
        <Current
          passport={current}
          revoking={revoke.isPending}
          onRevoke={() => revoke.mutate({ path: `/api/v1/lending/passports/${current.passport_id}/revoke` })}
        />
      )}
      {revoke.isError && <Problem error={revoke.error} />}
      <Panel title={current ? t("passport.another") : t("passport.create")} note={t("passport.createNote")}>
        <form
          className="space-y-6"
          onSubmit={(event) => {
            event.preventDefault();
            issue.mutate({ path: "/api/v1/lending/passports", body: { applicant_id: applicantId, days } });
          }}
        >
          <Days value={days} onChange={setDays} />
          {issue.isError && <Problem error={issue.error} />}
          <Button type="submit" className="h-11 px-5" disabled={issue.isPending}>
            {t("passport.submit")}
          </Button>
        </form>
      </Panel>
      {others.length > 0 && (
        <Panel title={t("passport.earlier")}>
          <ul className="divide-y rounded-lg border bg-card">
            {others.map((passport) => (
              <li key={passport.passport_id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <span>
                  <DateText value={passport.issued_at} time />
                </span>
                <span>{t(`verify.status.${passport.status}`)}</span>
                {passport.status === "valid" && (
                  <Button
                    variant="destructive"
                    className="h-11 px-4"
                    disabled={revoke.isPending}
                    onClick={() => revoke.mutate({ path: `/api/v1/lending/passports/${passport.passport_id}/revoke` })}
                  >
                    {t("passport.revoke")}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  );
}

function Current({ passport, revoking, onRevoke }: { passport: Passport; revoking: boolean; onRevoke: () => void }) {
  const t = useTranslations("lending");
  const { summary, assessment } = passport.content;
  const link = `${window.location.origin}/passport/verify?p=${passport.token}`;

  function download() {
    const file = new Blob([JSON.stringify({ passport: passport.token, content: passport.content }, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(file);
    const anchor = Object.assign(document.createElement("a"), { href: url, download: "agrogami-passport.json" });
    anchor.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="grid gap-8 rounded-xl border bg-card p-5 sm:p-8 md:grid-cols-[auto_1fr]">
      <div className="space-y-3 justify-self-center text-center">
        <a href={link} className="inline-block rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
          <QRCodeSVG value={link} size={240} marginSize={4} level="M" title={t("passport.qr")} />
        </a>
        <p className="max-w-60 text-sm text-muted-foreground">{t("passport.scan")}</p>
      </div>
      <div className="space-y-5">
        <AssessmentLine assessment={assessment} />
        <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
          <Fact name={t("facts.records")}>{String(summary.records)}</Fact>
          <Fact name={t("facts.days")}>
            {summary.days_covered === null
              ? t("unknown")
              : t("facts.dayCount", { covered: String(summary.days_covered), total: String(summary.window_days) })}
          </Fact>
          <Fact name={t("facts.in")}>
            <Money value={summary.money_in} />
          </Fact>
          <Fact name={t("facts.out")}>
            <Money value={summary.money_out} />
          </Fact>
          <Fact name={t("passport.issued")}>
            <DateText value={passport.issued_at} />
          </Fact>
          <Fact name={t("passport.expires")}>
            <DateText value={passport.expires_at} />
          </Fact>
        </dl>
        <div className="flex flex-wrap gap-3">
          <Button variant="outline" className="h-11 px-4" onClick={download}>
            {t("passport.download")}
          </Button>
          <Button variant="destructive" className="h-11 px-4" disabled={revoking} onClick={onRevoke}>
            {t("passport.revoke")}
          </Button>
        </div>
        <p className="max-w-prose text-sm text-muted-foreground">{t("passport.downloadNote")}</p>
      </div>
    </section>
  );
}

export function Fact({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-muted-foreground">{name}</dt>
      <dd className="text-lg font-semibold">{children}</dd>
    </div>
  );
}
