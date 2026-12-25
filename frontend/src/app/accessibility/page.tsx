import { featureMetadata } from "@/components/feature-page";
import { PolicyPage } from "@/components/trust/layout";

export const generateMetadata = featureMetadata("accessibility");

export default function Page() {
  return <PolicyPage id="accessibility" />;
}
