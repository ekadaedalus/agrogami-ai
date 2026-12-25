import { Suspense } from "react";
import { DemoPage } from "@/components/demo/demo-page";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";

export const generateMetadata = featureMetadata("demo");

export default function Page() {
  return (
    <div className="space-y-4">
      <FeatureHeading id="demo" />
      <Suspense>
        <DemoPage />
      </Suspense>
    </div>
  );
}
