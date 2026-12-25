import { featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";
import { TrustPage } from "@/components/trust/layout";
import { RealRecords } from "@/components/trust/real-records";
import { useTranslations } from "next-intl";

export const generateMetadata = featureMetadata("realRecords");

export default function Page() {
  const t = useTranslations("trust.realRecords");
  return (
    <TrustPage id="realRecords" lead={t("lead")}>
      <div className="space-y-3">
        <p>{t("hidden")}</p>
        <p>{t("noScore")}</p>
      </div>
      <AccessGate>
        <RealRecords />
      </AccessGate>
    </TrustPage>
  );
}
