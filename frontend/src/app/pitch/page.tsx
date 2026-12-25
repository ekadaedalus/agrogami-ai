import { featureMetadata } from "@/components/feature-page";
import { Pitch } from "@/components/trust/pitch";

export const generateMetadata = featureMetadata("pitch");

export default function Page() {
  return <Pitch />;
}
