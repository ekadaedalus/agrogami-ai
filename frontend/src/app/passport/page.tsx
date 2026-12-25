import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { PassportPage } from "@/components/lending/passport";
import { useTranslations } from "next-intl";

export const generateMetadata = featureMetadata("passport");

export default function Page() {
  const t = useTranslations("lending");
  return (
    <div className="max-w-5xl space-y-8">
      <div className="space-y-3">
        <FeatureHeading id="passport" />
        <p className="max-w-prose text-lg text-muted-foreground">{t("intro.passport")}</p>
      </div>
      <PassportPage />
    </div>
  );
}
