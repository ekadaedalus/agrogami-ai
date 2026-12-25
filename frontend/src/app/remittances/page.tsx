import { useTranslations } from "next-intl";
import { RemittancesContent } from "@/components/borrower/remittances";
import { NoScoreNotice } from "@/components/borrower/notice";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("remittances");

export default function Page() {
  const t = useTranslations("borrower.remittances");
  return (
    <div className="space-y-6">
      <FeatureHeading id="remittances" />
      <p className="max-w-prose text-lg">{t("intro")}</p>
      <NoScoreNotice />
      <AccessGate>
        <RemittancesContent />
      </AccessGate>
    </div>
  );
}
