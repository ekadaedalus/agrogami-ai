import { Chat } from "@/components/chat/chat";
import { FeatureHeading, featureMetadata } from "@/components/feature-page";
import { AccessGate } from "@/components/lending/access";

export const generateMetadata = featureMetadata("chat");

export default function Page() {
  return (
    <div className="space-y-6">
      <FeatureHeading id="chat" />
      <AccessGate>
        <Chat />
      </AccessGate>
    </div>
  );
}
