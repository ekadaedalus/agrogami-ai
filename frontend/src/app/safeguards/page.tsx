import { featureMetadata } from "@/components/feature-page";
import { Safeguards } from "@/components/trust/safeguards";

export const generateMetadata = featureMetadata("safeguards");

export default function Page() {
  return <Safeguards />;
}
