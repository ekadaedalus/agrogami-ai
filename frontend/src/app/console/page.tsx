import { Console } from "@/components/evidence/console";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("console");

export default function Page() {
  return (
    <div className="space-y-6">
      <FeatureHeading id="console" />
      <AccessGate>
        <Console />
      </AccessGate>
    </div>
  );
}
