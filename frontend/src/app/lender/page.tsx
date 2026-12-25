import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { LenderDesk } from "@/components/lending/desk";
import { useTranslations } from "next-intl";

export const generateMetadata = featureMetadata("lender");

export default function Page() {
  const t = useTranslations("lending");
  return (
    <div className="max-w-5xl space-y-8">
      <div className="space-y-3">
        <FeatureHeading id="lender" />
        <p className="max-w-prose text-lg text-muted-foreground">{t("intro.lender")}</p>
      </div>
      <LenderDesk />
    </div>
  );
}
