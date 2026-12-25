"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { CHANNELS_API, checkedSamplesSchema } from "./data";
import { ReportView } from "./report";

/** Public: a fixed list of made-up messages. It takes no text, so nobody can send a real message here. */
export function SecondCountry() {
  const t = useTranslations("channels.country");
  const names = useTranslations("channels.sample");
  const shared = useTranslations("shared");
  const [chosen, setChosen] = useState(0);
  const examples = useQuery({
    queryKey: ["channels", "second-country"],
    queryFn: ({ signal }) => api(`${CHANNELS_API}/second-country`, checkedSamplesSchema, { signal }),
    staleTime: Infinity,
  });
  if (examples.isError)
    return (
      <div role="alert" className="space-y-3 border-l-4 border-destructive pl-4">
        <p>{t("offline")}</p>
        <Button variant="outline" className="h-11 px-4" onClick={() => examples.refetch()}>
          {shared("retry")}
        </Button>
      </div>
    );
  if (!examples.data) return <p role="status">{t("loading")}</p>;
  const example = examples.data[chosen];
  return (
    <div className="max-w-4xl space-y-6">
      <div role="group" aria-label={t("choose")} className="space-y-2">
        <p aria-hidden>{t("choose")}</p>
        <div className="flex flex-wrap gap-2">
          {examples.data.map(({ id }, index) => (
            <Button
              key={id}
              variant="outline"
              aria-pressed={index === chosen}
              className={cn("h-11 px-4", index === chosen && "border-primary bg-accent")}
              onClick={() => setChosen(index)}
            >
              {names(id)}
            </Button>
          ))}
        </div>
      </div>
      <section className="space-y-3">
        <h2 className="text-xl font-semibold">{t("messages")}</h2>
        <ol className="max-w-xl space-y-2">
          {example.messages.map((message, index) => (
            <li key={index} lang="en" className="rounded-2xl rounded-tl-sm bg-secondary px-4 py-3 break-words">
              {message}
            </li>
          ))}
        </ol>
      </section>
      <ReportView key={example.id} report={example.report} />
    </div>
  );
}
