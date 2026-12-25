import { useTranslations } from "next-intl";
import { NextStepsContent } from "@/components/evidence/pages";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("nextSteps");

export default function Page() {
  const t = useTranslations("evidence");
  return (
    <div className="space-y-6">
      <FeatureHeading id="nextSteps" />
      <p className="max-w-prose text-lg">{t("checks.intro")}</p>
      <AccessGate>
        <NextStepsContent />
      </AccessGate>
    </div>
  );
}
