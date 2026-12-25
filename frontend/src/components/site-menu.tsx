"use client";

import { LockIcon, MenuIcon, XIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetClose, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { FEATURE_GROUPS, FEATURES, type FeatureId, type PageState } from "@/lib/features";
import { cn } from "@/lib/utils";

export function MenuLinks({ onNavigate }: { onNavigate?: () => void }) {
  const t = useTranslations("shared");
  const pathname = usePathname();
  return (
    <nav aria-label={t("menu")} className="space-y-5 px-3 py-5">
      {FEATURE_GROUPS.map((group) => (
        <section key={group.id} aria-labelledby={`menu-${group.id}`}>
          <h2 id={`menu-${group.id}`} className="px-3 pb-1 text-sm font-semibold text-muted-foreground">
            {t(`groups.${group.id}`)}
          </h2>
          <ul>
            {(Object.entries(group.features) as [FeatureId, { href: string; state: PageState }][]).map(([id, { href, state }]) => (
              <li key={id}>
                <Link
                  href={href}
                  onClick={onNavigate}
                  aria-current={pathname === href ? "page" : undefined}
                  className={cn(
                    "flex min-h-10 flex-wrap items-center justify-between gap-x-2 rounded-lg px-3 text-[0.95rem] outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring/50",
                    pathname === href && "bg-accent font-semibold text-accent-foreground",
                  )}
                >
                  {t(`features.${id}.title`)}
                  {state === "code" && (
                    <span>
                      <LockIcon aria-hidden className="size-3.5 text-muted-foreground" />
                      <span className="sr-only">({t("needsCode")})</span>
                    </span>
                  )}
                  {state === "notBuilt" && (
                    <span className="text-xs font-normal text-muted-foreground">{t("notBuiltShort")}</span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </nav>
  );
}

/** The line under the header. The one page with real records must not claim to be synthetic. */
export function Notice() {
  const t = useTranslations("shared");
  const real = usePathname() === FEATURES.find(({ id }) => id === "realRecords")?.href;
  return (
    <p className="bg-primary px-4 py-1 text-sm text-primary-foreground lg:px-6">{t(real ? "noticeReal" : "notice")}</p>
  );
}

export function MobileMenu() {
  const t = useTranslations("shared");
  const [open, setOpen] = useState(false);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger render={<Button variant="outline" className="h-11 px-3 lg:hidden" />}>
        <MenuIcon aria-hidden />
        {t("menu")}
      </SheetTrigger>
      <SheetContent side="left" showCloseButton={false} className="gap-0 overflow-y-auto">
        <div className="flex items-center justify-between border-b px-6 py-3">
          <SheetTitle>{t("menu")}</SheetTitle>
          <SheetClose render={<Button variant="ghost" className="size-11" aria-label={t("closeMenu")} />}>
            <XIcon aria-hidden />
          </SheetClose>
        </div>
        <MenuLinks onNavigate={() => setOpen(false)} />
      </SheetContent>
    </Sheet>
  );
}
