"use client";

import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { reset: () => void }) {
  const t = useTranslations("shared");
  return (
    <div role="alert" className="max-w-2xl space-y-4">
      <h1 className="text-3xl leading-snug font-semibold">{t("error")}</h1>
      <p className="text-muted-foreground">{t("errorHelp")}</p>
      <Button onClick={reset} className="h-11 px-4">
        {t("retry")}
      </Button>
    </div>
  );
}
