import { useTranslations } from "next-intl";
import { SeasonalContent } from "@/components/borrower/seasonal";
import { NoScoreNotice } from "@/components/borrower/notice";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("seasonal");

export default function Page() {
  const t = useTranslations("borrower.seasonal");
  return (
    <div className="space-y-6">
      <FeatureHeading id="seasonal" />
      <p className="max-w-prose text-lg">{t("intro")}</p>
      <NoScoreNotice />
      <AccessGate>
        <SeasonalContent />
      </AccessGate>
    </div>
  );
}
