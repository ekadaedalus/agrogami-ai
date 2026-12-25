import { useTranslations } from "next-intl";
import { AddEvidence } from "@/components/channels/add-evidence";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("addEvidence");

export default function Page() {
  const t = useTranslations("channels.evidence");
  return (
    <div className="space-y-6">
      <FeatureHeading id="addEvidence" />
      <p className="max-w-prose text-lg">{t("intro")}</p>
      <p className="max-w-prose text-muted-foreground">{t("privacy")}</p>
      <AccessGate>
        <AddEvidence />
      </AccessGate>
    </div>
  );
}
