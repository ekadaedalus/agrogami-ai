import { useTranslations } from "next-intl";
import { SourcesContent } from "@/components/evidence/pages";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("sources");

export default function Page() {
  const t = useTranslations("evidence");
  return (
    <div className="space-y-6">
      <FeatureHeading id="sources" />
      <p className="max-w-prose text-lg">{t("sources.intro")}</p>
      <AccessGate>
        <SourcesContent />
      </AccessGate>
    </div>
  );
}
