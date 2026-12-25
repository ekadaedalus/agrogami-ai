import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { VerifyPassport } from "@/components/lending/verify";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("lending.verify");
  return { title: t("title"), robots: { index: false } };
}

export default async function Page({ searchParams }: { searchParams: Promise<{ p?: string | string[] }> }) {
  const [{ p }, t] = await Promise.all([searchParams, getTranslations("lending.verify")]);
  return (
    <div className="space-y-6">
      <h1 className="text-3xl leading-snug font-semibold text-balance">{t("title")}</h1>
      <VerifyPassport token={typeof p === "string" ? p : undefined} />
    </div>
  );
}
