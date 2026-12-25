import { featureMetadata } from "@/components/feature-page";
import { PolicyPage } from "@/components/trust/layout";

export const generateMetadata = featureMetadata("privacy");

export default function Page() {
  return <PolicyPage id="privacy" />;
}
