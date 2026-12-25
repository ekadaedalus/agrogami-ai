export const LOCALES = ["bn", "en"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "bn";
export const LOCALE_COOKIE = "agrogami_language";

/** One message file per product area. The file name is the namespace. */
export const NAMESPACES = [
  "shared",
  "evidence",
  "lending",
  "operations",
  "trust",
  "chat",
  "borrower",
  "demo",
  "channels",
] as const;

export function toLocale(value: string | undefined): Locale {
  return LOCALES.find((locale) => locale === value) ?? DEFAULT_LOCALE;
}
