import { featureMetadata } from "@/components/feature-page";
import { ModelCard } from "@/components/trust/model-card";

export const generateMetadata = featureMetadata("modelCard");

export default function Page() {
  return <ModelCard />;
}
