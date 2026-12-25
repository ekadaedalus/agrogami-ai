import { useTranslations } from "next-intl";
import { AffordabilityContent } from "@/components/evidence/pages";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("affordability");

export default function Page() {
  const t = useTranslations("evidence");
  return (
    <div className="space-y-6">
      <FeatureHeading id="affordability" />
      <p className="max-w-prose text-lg">{t("loan.intro")}</p>
      <AccessGate>
        <AffordabilityContent />
      </AccessGate>
    </div>
  );
}
