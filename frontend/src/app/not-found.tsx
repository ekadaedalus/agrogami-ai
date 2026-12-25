import Link from "next/link";
import { useTranslations } from "next-intl";
import { buttonVariants } from "@/components/ui/button";

export default function NotFound() {
  const t = useTranslations("shared");
  return (
    <div className="max-w-2xl space-y-4">
      <h1 className="text-3xl leading-snug font-semibold">{t("notFound")}</h1>
      <p className="text-muted-foreground">{t("notFoundHelp")}</p>
      <Link href="/" className={buttonVariants({ className: "h-11 px-4" })}>
        {t("goHome")}
      </Link>
    </div>
  );
}
