import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { SharePage } from "@/components/lending/share";
import { useTranslations } from "next-intl";

export const generateMetadata = featureMetadata("share");

export default function Page() {
  const t = useTranslations("lending");
  return (
    <div className="max-w-5xl space-y-8">
      <div className="space-y-3">
        <FeatureHeading id="share" />
        <p className="max-w-prose text-lg text-muted-foreground">{t("intro.share")}</p>
      </div>
      <SharePage />
    </div>
  );
}
