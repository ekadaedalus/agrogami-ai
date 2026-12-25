"use client";

import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api";

type Query<Data> = { data: Data | undefined; error: Error | null; refetch: () => unknown };

/** Loading, error and ready for one request. Server error text is never shown. */
export function QueryState<Data>({ query, children }: { query: Query<Data>; children: (data: Data) => React.ReactNode }) {
  const t = useTranslations("evidence");
  const shared = useTranslations("shared");
  if (query.data !== undefined) return children(query.data);
  if (query.error) {
    const status = query.error instanceof ApiError ? query.error.status : 0;
    const reason = status === 401 ? "signedOut" : status === 403 ? "denied" : status === 404 ? "missing" : "offline";
    return (
      <div role="alert" className="space-y-3 border-l-4 border-destructive pl-4">
        <p>{t(`problem.${reason}`)}</p>
        {reason === "offline" && (
          <Button variant="outline" className="h-11 px-4" onClick={() => query.refetch()}>
            {shared("retry")}
          </Button>
        )}
      </div>
    );
  }
  return (
    <div role="status" className="space-y-3">
      <span className="sr-only">{t("loading")}</span>
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-16 w-2/3" />
    </div>
  );
}
