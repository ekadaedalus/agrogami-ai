import type { Locale } from "@/i18n/config";

/**
 * Money arrives from the API as a decimal string and is never turned into a JavaScript number, so it is
 * shown exactly. Digits stay Western in both languages, as in the reviewed Streamlit interface.
 * Missing money is unknown, never zero: callers handle null themselves.
 */
export function formatTaka(amount: string, locale: Locale): string {
  const formatted = new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 20,
  }).format(amount as Intl.StringNumericLiteral);
  return locale === "bn" ? `${formatted} টাকা` : `Tk ${formatted}`;
}
