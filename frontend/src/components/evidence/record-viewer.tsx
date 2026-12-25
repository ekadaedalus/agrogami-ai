"use client";

import { XIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { createContext, useCallback, useContext, useState } from "react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetClose, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { useNumberSource } from "./data";
import { NumberSourceView } from "./number-source";
import { QueryState } from "./query-state";

const OpenRecord = createContext<(eventId: string) => void>(() => undefined);

/** Opens the source of one record, from anywhere inside a RecordViewer. */
export const useOpenRecord = () => useContext(OpenRecord);

export function RecordViewer({ applicantId, children }: { applicantId: string; children: React.ReactNode }) {
  const t = useTranslations("evidence");
  const [eventId, setEventId] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const show = useCallback((id: string) => {
    setEventId(id);
    setOpen(true);
  }, []);
  return (
    <OpenRecord.Provider value={show}>
      {children}
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent
          showCloseButton={false}
          className="gap-0 overflow-y-auto text-base data-[side=right]:w-full data-[side=right]:sm:max-w-3xl"
        >
          <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b bg-popover px-4 py-3 sm:px-6">
            <SheetTitle className="text-lg">{t("source.title")}</SheetTitle>
            <SheetClose render={<Button variant="ghost" className="size-11" aria-label={t("close")} />}>
              <XIcon aria-hidden />
            </SheetClose>
          </div>
          <div className="px-4 py-5 sm:px-6">
            {eventId && <LoadedSource key={eventId} applicantId={applicantId} eventId={eventId} />}
          </div>
        </SheetContent>
      </Sheet>
    </OpenRecord.Provider>
  );
}

function LoadedSource({ applicantId, eventId }: { applicantId: string; eventId: string }) {
  return <QueryState query={useNumberSource(applicantId, eventId)}>{(source) => <NumberSourceView source={source} />}</QueryState>;
}
