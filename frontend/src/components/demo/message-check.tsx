"use client";

import { ScanSearchIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { NumberSourceView } from "@/components/evidence/number-source";
import { QueryState } from "@/components/evidence/query-state";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { type Examples, useExamples } from "./data";

type Id = Examples[number]["id"];

/** The home page's first screen: tap a made-up SMS and it becomes a checked record beside its statement row. */
export function MessageCheck() {
  const t = useTranslations("demo.home");
  const examples = useExamples();
  return (
    <section aria-labelledby="try-title" className="max-w-4xl space-y-4 rounded-2xl border bg-card p-4 sm:p-6">
      <h2 id="try-title" className="text-xl font-semibold">
        {t("title")}
      </h2>
      <div className="min-h-64">
        <QueryState query={examples}>{(list) => <Try examples={list} />}</QueryState>
      </div>
    </section>
  );
}

function Try({ examples }: { examples: Examples }) {
  const t = useTranslations("demo.home");
  const [chosen, setChosen] = useState<Id>("matches");
  const [checked, setChecked] = useState(false);
  const example = examples.find((item) => item.id === chosen);
  if (!example) return null;
  return (
    <div className="space-y-5">
      <div role="group" aria-label={t("choose")} className="grid grid-cols-2 gap-2 sm:max-w-md">
        {examples.map(({ id }) => (
          <button
            key={id}
            type="button"
            aria-pressed={id === chosen}
            onClick={() => {
              setChosen(id);
              setChecked(false);
            }}
            className={cn(
              "min-h-11 rounded-lg border px-3 py-1.5 text-sm font-medium outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
              id === chosen ? "border-primary bg-accent" : "text-muted-foreground hover:bg-accent",
            )}
          >
            {t(`example.${id}`)}
          </button>
        ))}
      </div>
      {!checked && (
        <>
          <p lang="en" className="max-w-xl rounded-2xl rounded-tl-sm bg-secondary px-4 py-3 break-words" data-testid="raw-sms">
            {example.source.sms?.segments.map((segment) => segment.text).join("")}
          </p>
          <Button variant="outline" className="h-12 border-primary px-5 text-base" onClick={() => setChecked(true)}>
            <ScanSearchIcon aria-hidden />
            {t("check")}
          </Button>
        </>
      )}
      <div aria-live="polite">
        {checked && (
          <div className="space-y-5 motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-bottom-2">
            <p className={cn("border-l-4 pl-4 text-lg font-medium", chosen === "matches" ? "border-chart-3" : "border-destructive")}>
              {t(`result.${chosen}`)}
            </p>
            <NumberSourceView source={example.source} />
          </div>
        )}
      </div>
    </div>
  );
}
