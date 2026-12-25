import type { Locale } from "@/i18n/config";
import { formatTaka } from "@/lib/format";
import type { Figure } from "./data";

/** Western digits in both languages, like formatTaka. Times are shown in Dhaka time. */
const tag = (locale: Locale) => (locale === "bn" ? "bn-BD-u-nu-latn" : "en-GB");

export function formatTime(value: string, locale: Locale): string {
  return new Intl.DateTimeFormat(tag(locale), {
    timeZone: "Asia/Dhaka",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

/** A calendar day such as 2026-10-22. It has no time zone, so none is applied. */
export function formatDay(value: string, locale: Locale): string {
  return new Intl.DateTimeFormat(tag(locale), { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" }).format(
    new Date(`${value}T00:00:00Z`),
  );
}

export function formatFigure(
  figure: Pick<Figure, "unit" | "value">,
  locale: Locale,
  text: { unknown: string; days: (count: string) => string },
): string {
  if (figure.value === null) return text.unknown;
  if (figure.unit === "taka") return formatTaka(figure.value, locale);
  if (figure.unit === "days") return text.days(figure.value);
  return new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 1 }).format(
    figure.value as Intl.StringNumericLiteral,
  );
}
