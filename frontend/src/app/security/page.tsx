import { featureMetadata } from "@/components/feature-page";
import { PolicyPage } from "@/components/trust/layout";

export const generateMetadata = featureMetadata("security");

export default function Page() {
  return <PolicyPage id="security" />;
}
