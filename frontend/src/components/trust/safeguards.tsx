import { useMessages, useTranslations } from "next-intl";
import { Points, Section, TrustPage } from "./layout";
import { RealTotals } from "./real-totals";

export function Safeguards() {
  const t = useTranslations("trust.safeguards");
  const text = useMessages().trust.safeguards;
  return (
    <TrustPage id="safeguards" lead={t("lead")}>
      <RealTotals />
      <Section title={t("inPlaceTitle")}><Points items={Object.values(text.inPlace)} /></Section>
      <Section title={t("missingTitle")}><Points items={Object.values(text.missing)} /></Section>
    </TrustPage>
  );
}
