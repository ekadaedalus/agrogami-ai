import { useTranslations } from "next-intl";
import { GamingContent } from "@/components/evidence/pages";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("gaming");

export default function Page() {
  const t = useTranslations("evidence");
  return (
    <div className="space-y-6">
      <FeatureHeading id="gaming" />
      <p className="max-w-prose text-lg">{t("signals.intro")}</p>
      <AccessGate>
        <GamingContent />
      </AccessGate>
    </div>
  );
}
