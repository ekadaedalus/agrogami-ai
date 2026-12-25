import { useTranslations } from "next-intl";

const TYPES = [
  "Receipt",
  "Payment",
  "Send Money",
  "Cash In",
  "Cash Out",
  "Reversal",
  "Bank to bKash",
  "Mobile Recharge",
  "Mobile Recharge Reversal",
] as const;

/** The type printed on a statement row, in the reader's language. A type we do not know is shown as it was printed. */
export function useTransactionType() {
  const t = useTranslations("shared.transactionTypes");
  return (label: string) => {
    const known = TYPES.find((type) => type === label);
    return known ? t(known) : label;
  };
}
