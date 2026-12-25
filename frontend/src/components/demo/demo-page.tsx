"use client";

import { ArrowLeftIcon, ArrowRightIcon, LockIcon } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { EvidenceBasePath, useApplicants } from "@/components/evidence/data";
import { QueryState } from "@/components/evidence/query-state";
import { RecordViewer } from "@/components/evidence/record-viewer";
import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { DEMO_API } from "./data";
import { STORIES, STORY_IDS, type StoryId } from "./steps";

/** Five cards, or one card's story when the address has `?case=`. No access code is asked for or sent. */
export function DemoPage() {
  const asked = useSearchParams().get("case");
  const story = STORY_IDS.find((id) => id === asked);
  return <EvidenceBasePath value={DEMO_API}>{story ? <Story key={story} id={story} /> : <Cards />}</EvidenceBasePath>;
}

const card = "flex h-full min-h-32 gap-4 rounded-2xl border bg-card p-4 sm:p-5";

function Cards() {
  const t = useTranslations("demo");
  useApplicants(); // read now, so the first story opens without waiting
  return (
    <div className="space-y-6">
      <p className="max-w-prose text-lg text-muted-foreground">{t("intro")}</p>
      <ol className="grid max-w-4xl gap-4 md:grid-cols-2">
        {STORY_IDS.map((id, index) => (
          <li key={id}>
            <Link
              href={`/demo?case=${id}`}
              className={cn(card, "outline-none hover:border-primary hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50")}
            >
              <CardNumber number={index + 1} />
              <span className="min-w-0 flex-1">
                <span className="block text-lg font-semibold">{t(`cards.${id}.title`)}</span>
                <span className="block text-muted-foreground">{t(`cards.${id}.about`)}</span>
              </span>
              <ArrowRightIcon aria-hidden className="mt-1 size-5 shrink-0" />
            </Link>
          </li>
        ))}
        <li className="md:col-span-2">
          <div className={cn(card, "min-h-0")}>
            <CardNumber number={STORY_IDS.length + 1} />
            <div className="min-w-0 flex-1 space-y-2">
              <h2 className="text-lg font-semibold">{t("cards.real.title")}</h2>
              <p className="text-muted-foreground">{t("cards.real.about")}</p>
              <Link href="/real-records" className={cn(buttonVariants({ variant: "outline" }), "h-11 px-4")}>
                <LockIcon aria-hidden />
                {t("cards.real.open")}
              </Link>
            </div>
          </div>
        </li>
      </ol>
    </div>
  );
}

function CardNumber({ number }: { number: number }) {
  return (
    <span aria-hidden className="flex size-9 shrink-0 items-center justify-center rounded-full bg-secondary font-semibold tabular-nums">
      {number}
    </span>
  );
}

function Story({ id }: { id: StoryId }) {
  const t = useTranslations("demo");
  const applicants = useApplicants();
  const [step, setStep] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const { applicant, steps } = STORIES[id];
  const [name, Step] = steps[step];
  const next = STORY_IDS[STORY_IDS.indexOf(id) + 1];

  // After a tap on Next or Back, start reading at the new step instead of at the bottom of the old one.
  useEffect(() => {
    if (!moved.current) return;
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView({ block: "start" });
  }, [step]);
  const go = (to: number) => {
    moved.current = true;
    setStep(to);
  };

  return (
    <div className="max-w-5xl space-y-6">
      <Link href="/demo" className="inline-flex min-h-11 items-center gap-2 font-medium underline underline-offset-4">
        <ArrowLeftIcon aria-hidden className="size-4" />
        {t("allCards")}
      </Link>
      <div className="space-y-2">
        <p className="font-medium text-muted-foreground">
          {t(`cards.${id}.title`)} · {t("step", { step: step + 1, total: steps.length })}
        </p>
        <h2 ref={heading} tabIndex={-1} className="scroll-mt-28 text-2xl font-semibold text-balance outline-none">
          {t(`steps.${id}.${name}.title` as Parameters<typeof t>[0])}
        </h2>
        <p className="max-w-prose text-lg text-muted-foreground">{t(`steps.${id}.${name}.text` as Parameters<typeof t>[0])}</p>
      </div>
      <QueryState query={applicants}>
        {(list) => {
          const found = list.find((item) => item.key === applicant);
          if (!found) return null;
          return (
            <RecordViewer applicantId={found.applicant_id}>
              <Step key={name} applicantId={found.applicant_id} />
            </RecordViewer>
          );
        }}
      </QueryState>
      <div className="flex flex-wrap gap-3 border-t pt-5">
        {step > 0 && (
          <Button variant="outline" className="h-12 px-5 text-base" onClick={() => go(step - 1)}>
            {t("back")}
          </Button>
        )}
        {step < steps.length - 1 ? (
          <Button className="h-12 px-5 text-base" onClick={() => go(step + 1)}>
            {t("next")}
            <ArrowRightIcon aria-hidden />
          </Button>
        ) : (
          <Link href={next ? `/demo?case=${next}` : "/demo"} className={cn(buttonVariants(), "h-auto min-h-12 shrink px-5 py-2 text-base whitespace-normal")}>
            {next ? t("nextCard", { title: t(`cards.${next}.title`) }) : t("allCards")}
          </Link>
        )}
      </div>
    </div>
  );
}
