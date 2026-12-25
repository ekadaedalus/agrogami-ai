import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";
import { SystemPage } from "@/components/operations/system-page";

export const generateMetadata = featureMetadata("system");

export default function Page() {
  return (
    <div className="space-y-6">
      <FeatureHeading id="system" />
      <AccessGate>
        <SystemPage />
      </AccessGate>
    </div>
  );
}
