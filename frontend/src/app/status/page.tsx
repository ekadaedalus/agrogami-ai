import { featureMetadata } from "@/components/feature-page";
import { StatusTable } from "@/components/trust/status-table";

export const generateMetadata = featureMetadata("status");

export default function Page() {
  return <StatusTable />;
}
