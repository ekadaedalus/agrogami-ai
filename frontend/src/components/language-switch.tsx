import { useLocale, useTranslations } from "next-intl";
import { setLanguage } from "@/i18n/actions";
import { LOCALES } from "@/i18n/config";
import { cn } from "@/lib/utils";

const NAMES = { bn: "বাংলা", en: "English" };

/** A plain form, so switching works before (or without) JavaScript. */
export function LanguageSwitch() {
  const current = useLocale();
  const t = useTranslations("shared");
  return (
    <form action={setLanguage} role="group" aria-label={t("language")} className="flex rounded-lg border bg-card p-0.5">
      {LOCALES.map((locale) => (
        <button
          key={locale}
          name="language"
          value={locale}
          lang={locale}
          aria-pressed={locale === current}
          className={cn(
            "min-h-10 rounded-md px-3 text-sm font-medium outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
            locale === current ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {NAMES[locale]}
        </button>
      ))}
    </form>
  );
}
