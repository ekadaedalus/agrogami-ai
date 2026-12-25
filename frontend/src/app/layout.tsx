import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getTranslations } from "next-intl/server";
import "@fontsource/hind-siliguri/400.css";
import "@fontsource/hind-siliguri/500.css";
import "@fontsource/hind-siliguri/600.css";
import "./globals.css";
import { LanguageSwitch } from "@/components/language-switch";
import { Providers } from "@/components/providers";
import { MenuLinks, MobileMenu, Notice } from "@/components/site-menu";
import logo from "./icon.png";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("shared");
  return {
    title: { default: `${t("brand")} · ${t("tagline")}`, template: `%s · ${t("brand")}` },
    description: t("intro"),
  };
}

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const t = await getTranslations("shared");
  return (
    <html lang={await getLocale()}>
      <body>
        <NextIntlClientProvider>
          <Providers>
            <a
              href="#content"
              className="sr-only z-50 rounded-lg bg-primary px-4 py-3 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
            >
              {t("skip")}
            </a>
            <header className="sticky top-0 z-40 border-b bg-card">
              <div className="flex min-h-16 flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2 lg:px-6">
                <MobileMenu />
                <Link href="/" className="flex min-h-11 items-center gap-2 text-lg font-semibold">
                  <Image src={logo} alt="" width={36} height={36} priority />
                  <span className="max-sm:sr-only">{t("brand")}</span>
                </Link>
                <div className="ml-auto">
                  <LanguageSwitch />
                </div>
              </div>
              <Notice />
            </header>
            <div className="lg:grid lg:grid-cols-[17rem_1fr]">
              <aside className="sticky top-24 hidden h-[calc(100dvh-6rem)] overflow-y-auto border-r bg-card lg:block">
                <MenuLinks />
              </aside>
              <main id="content" tabIndex={-1} className="min-w-0 px-4 py-8 outline-none sm:px-8 lg:px-12 lg:py-12">
                {children}
              </main>
            </div>
          </Providers>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
