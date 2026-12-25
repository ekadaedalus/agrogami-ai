import { useTranslations } from "next-intl";
import { SignUp } from "@/components/channels/signup";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";

export const generateMetadata = featureMetadata("signup");

export default function Page() {
  const t = useTranslations("channels.signup");
  return (
    <div className="space-y-6">
      <FeatureHeading id="signup" />
      <p className="max-w-prose text-lg">{t("intro")}</p>
      <SignUp />
    </div>
  );
}
