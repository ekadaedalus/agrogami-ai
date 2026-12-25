import { useTranslations } from "next-intl";
import { SecondCountry } from "@/components/channels/second-country";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";

export const generateMetadata = featureMetadata("secondCountry");

export default function Page() {
  const t = useTranslations("channels.country");
  return (
    <div className="space-y-6">
      <FeatureHeading id="secondCountry" />
      <p className="max-w-prose text-lg">{t("intro")}</p>
      <p className="max-w-prose">{t("currency")}</p>
      <SecondCountry />
      <p className="max-w-prose border-t pt-6 text-muted-foreground">{t("limits")}</p>
    </div>
  );
}
