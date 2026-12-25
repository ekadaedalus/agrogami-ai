import { useTranslations } from "next-intl";
import { BorrowerContent } from "@/components/borrower/home";
import { NoScoreNotice } from "@/components/borrower/notice";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("borrower");

export default function Page() {
  const t = useTranslations("borrower.home");
  return (
    <div className="space-y-6">
      <FeatureHeading id="borrower" />
      <p className="max-w-prose text-lg">{t("intro")}</p>
      <NoScoreNotice />
      <AccessGate>
        <BorrowerContent />
      </AccessGate>
    </div>
  );
}
