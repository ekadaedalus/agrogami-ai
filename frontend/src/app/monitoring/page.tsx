import { useTranslations } from "next-intl";
import { MonitoringContent } from "@/components/borrower/monitoring";
import { NoScoreNotice } from "@/components/borrower/notice";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("monitoring");

export default function Page() {
  const t = useTranslations("borrower.monitoring");
  return (
    <div className="space-y-6">
      <FeatureHeading id="monitoring" />
      <p className="max-w-prose text-lg">{t("intro")}</p>
      <NoScoreNotice />
      <AccessGate>
        <MonitoringContent />
      </AccessGate>
    </div>
  );
}
