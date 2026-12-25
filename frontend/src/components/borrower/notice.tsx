import { useTranslations } from "next-intl";

/** On all four pages: these measures sit beside the model and change nothing in it. */
export function NoScoreNotice() {
  return <p className="max-w-prose border-l-4 border-ember pl-4 font-medium">{useTranslations("borrower")("noScore")}</p>;
}
