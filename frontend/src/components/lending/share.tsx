"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { AccessGate } from "./access";
import {
  accessesSchema,
  consentSchema,
  lendersSchema,
  requestsSchema,
  SECTIONS,
  useLending,
  useLendingPost,
} from "./data";
import { AccessLog, ApplicantPicker, Choice, Choices, DateText, Days, Loading, Panel, Problem } from "./parts";

export function SharePage() {
  return (
    <AccessGate>
      <ApplicantPicker>{(id) => <Sharing applicantId={id} />}</ApplicantPicker>
    </AccessGate>
  );
}

function Sharing({ applicantId }: { applicantId: string }) {
  return (
    <>
      <Current applicantId={applicantId} />
      <NewConsent applicantId={applicantId} />
      <Requests applicantId={applicantId} />
      <Accesses applicantId={applicantId} />
    </>
  );
}

function Current({ applicantId }: { applicantId: string }) {
  const t = useTranslations("lending");
  const path = `/api/v1/lending/applicants/${applicantId}/consents` as const;
  const consents = useLending(path, z.array(consentSchema));
  const revoke = useLendingPost(consentSchema, [path]);
  const active = consents.data?.filter((consent) => consent.state === "active") ?? [];
  const ended = consents.data?.filter((consent) => consent.state !== "active").slice(0, 5) ?? [];
  return (
    <Panel title={t("share.now")}>
      {consents.isPending && <Loading />}
      {consents.isError && <Problem error={consents.error} retry={consents.refetch} />}
      {revoke.isError && <Problem error={revoke.error} />}
      <div aria-live="polite" className="space-y-3">
        {consents.data && active.length === 0 && <p>{t("share.nobody")}</p>}
        {active.map((consent) => (
          <div
            key={consent.consent_id}
            className="flex flex-wrap items-center justify-between gap-4 rounded-lg border bg-card p-4"
          >
            <div>
              <p className="font-semibold">{consent.lender_name}</p>
              <p>{consent.sections.map((section) => t(`sections.${section}.name`)).join(", ")}</p>
              <p className="text-sm text-muted-foreground">
                {t.rich("share.until", { date: () => <DateText value={consent.expires_at} time /> })}
              </p>
            </div>
            <Button
              variant="destructive"
              className="h-11 px-4"
              disabled={revoke.isPending}
              onClick={() => revoke.mutate({ path: `/api/v1/lending/consents/${consent.consent_id}/revoke` })}
            >
              {t("share.stop")}
            </Button>
          </div>
        ))}
      </div>
      {ended.length > 0 && (
        <ul className="space-y-1 text-sm text-muted-foreground">
          {ended.map((consent) => (
            <li key={consent.consent_id}>
              {consent.lender_name}: {t(`consentState.${consent.state}`)}
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function NewConsent({ applicantId }: { applicantId: string }) {
  const t = useTranslations("lending");
  const lenders = useLending("/api/v1/lending/lenders", lendersSchema);
  const grant = useLendingPost(consentSchema, [`/api/v1/lending/applicants/${applicantId}/consents`]);
  const [lender, setLender] = useState<string>();
  const [sections, setSections] = useState<string[]>(["summary"]);
  const [days, setDays] = useState(7);
  if (lenders.isPending) return <Loading />;
  if (lenders.isError) return <Problem error={lenders.error} retry={lenders.refetch} />;
  const chosen = lender ?? (lenders.data.length === 1 ? lenders.data[0].lender_id : undefined);
  return (
    <Panel title={t("share.new")} note={t("share.newNote")}>
      <form
        className="space-y-6"
        onSubmit={(event) => {
          event.preventDefault();
          grant.mutate({
            path: "/api/v1/lending/consents",
            body: { applicant_id: applicantId, lender_id: chosen, sections, days },
          });
        }}
      >
        <Choices legend={t("share.who")}>
          {lenders.data.map((item) => (
            <Choice
              key={item.lender_id}
              type="radio"
              name="lender"
              checked={item.lender_id === chosen}
              onChange={() => setLender(item.lender_id)}
            >
              {item.name} {item.trial && <Badge variant="outline">{t("share.trial")}</Badge>}
            </Choice>
          ))}
        </Choices>
        <fieldset className="space-y-2">
          <legend className="pb-2 font-medium">{t("share.what")}</legend>
          {SECTIONS.map((section) => (
            <label key={section} className="flex min-h-11 cursor-pointer items-start gap-3 py-1">
              <input
                type="checkbox"
                className="mt-1 size-5 shrink-0 accent-primary"
                checked={sections.includes(section)}
                onChange={(event) =>
                  setSections(
                    event.target.checked ? [...sections, section] : sections.filter((other) => other !== section),
                  )
                }
              />
              <span>
                <span className="font-medium">{t(`sections.${section}.name`)}</span>
                <span className="block text-sm text-muted-foreground">{t(`sections.${section}.about`)}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <Days value={days} onChange={setDays} />
        {grant.isError && <Problem error={grant.error} />}
        <div className="flex flex-wrap items-center gap-4">
          <Button
            type="submit"
            className="h-11 px-5"
            disabled={!chosen || sections.length === 0 || grant.isPending}
          >
            {t("share.submit")}
          </Button>
          <p role="status">{grant.isSuccess && t("share.done")}</p>
        </div>
      </form>
    </Panel>
  );
}

function Requests({ applicantId }: { applicantId: string }) {
  const t = useTranslations("lending");
  const requests = useLending(`/api/v1/lending/applicants/${applicantId}/requests`, requestsSchema);
  if (!requests.data?.length) return null;
  return (
    <Panel title={t("share.requests")}>
      <ul className="space-y-3">
        {requests.data.map((request, index) => (
          <li key={index} className="rounded-lg border bg-card p-4">
            <p className="font-medium">{request.lender_name}</p>
            <p>{request.items.map((item) => t(`items.${item}`)).join(", ")}</p>
            {request.text && <p className="whitespace-pre-wrap">{request.text}</p>}
            <p className="text-sm text-muted-foreground">
              <DateText value={request.created_at} />
            </p>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Accesses({ applicantId }: { applicantId: string }) {
  const t = useTranslations("lending");
  const accesses = useLending(`/api/v1/lending/applicants/${applicantId}/accesses`, accessesSchema);
  return (
    <Panel title={t("log.title")} note={t("log.note")}>
      {accesses.isPending && <Loading />}
      {accesses.isError && <Problem error={accesses.error} retry={accesses.refetch} />}
      {accesses.data && <AccessLog accesses={accesses.data} />}
    </Panel>
  );
}
