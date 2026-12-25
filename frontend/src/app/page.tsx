import { ArrowRightIcon } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { MessageCheck } from "@/components/demo/message-check";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export default function Home() {
  const t = useTranslations("shared");
  return (
    <div className="space-y-8">
      <div className="max-w-2xl space-y-4">
        <h1 className="text-4xl leading-tight font-semibold text-balance sm:text-5xl sm:leading-tight">{t("tagline")}</h1>
        <p className="text-lg text-pretty text-muted-foreground">{t("intro")}</p>
        <Link href="/demo" className={cn(buttonVariants(), "h-12 px-6 text-base")}>
          {t("features.demo.title")}
          <ArrowRightIcon aria-hidden />
        </Link>
      </div>
      <MessageCheck />
    </div>
  );
}
