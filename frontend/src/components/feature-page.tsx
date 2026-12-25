import type { Metadata } from "next";
import { useTranslations } from "next-intl";
import { getTranslations } from "next-intl/server";
import type { FeatureId } from "@/lib/features";

/** Browser-tab title in the chosen language. Keep this export when replacing an empty page. */
export function featureMetadata(id: FeatureId) {
  return async (): Promise<Metadata> => {
    const t = await getTranslations("shared");
    return { title: t(`features.${id}.title`), description: t(`features.${id}.about`) };
  };
}

/** Page heading shared by every feature. */
export function FeatureHeading({ id }: { id: FeatureId }) {
  const t = useTranslations("shared");
  return <h1 className="text-3xl leading-snug font-semibold text-balance">{t(`features.${id}.title`)}</h1>;
}

/** The empty page. It says plainly that nothing is built, so a plan is never mistaken for a feature. */
export function EmptyFeature({ id }: { id: FeatureId }) {
  const t = useTranslations("shared");
  return (
    <div className="max-w-2xl space-y-4">
      <FeatureHeading id={id} />
      <p className="border-l-4 border-ember pl-4 text-lg font-medium">{t("notBuilt")}</p>
      <p className="text-muted-foreground">{t("planned", { about: t(`features.${id}.about`) })}</p>
    </div>
  );
}
