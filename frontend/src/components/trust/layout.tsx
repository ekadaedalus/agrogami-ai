import { useMessages, useTranslations } from "next-intl";
import { FeatureHeading } from "@/components/feature-page";
import type { FeatureId } from "@/lib/features";

export function TrustPage({ id, lead, children }: { id: FeatureId; lead: string; children: React.ReactNode }) {
  const t = useTranslations("trust.common");
  return (
    <article className="max-w-3xl space-y-10">
      <header className="space-y-4">
        <FeatureHeading id={id} />
        <p className="text-lg text-pretty text-muted-foreground">{lead}</p>
      </header>
      {children}
      {(id === "status" || id === "accessibility") && (
        <footer className="border-t pt-4 text-sm text-muted-foreground">{t("reviewed")}</footer>
      )}
    </article>
  );
}

export function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export function Points({ items, ordered = false }: { items: React.ReactNode[]; ordered?: boolean }) {
  const List = ordered ? "ol" : "ul";
  return (
    <List className={`${ordered ? "list-decimal" : "list-disc"} space-y-2 pl-6`}>
      {items.map((item, index) => <li key={index}>{item}</li>)}
    </List>
  );
}

/** Something we have not measured, decided or found a source for. */
export function Todo({ children }: { children: React.ReactNode }) {
  const t = useTranslations("trust.common");
  return (
    <p className="border-l-4 border-ember pl-4">
      <strong>{t("todo")}: </strong>
      {children}
    </p>
  );
}

export type PolicyId = "terms" | "privacy" | "security" | "accessibility";
type PolicySection = { title: string; text?: string; points?: Record<string, string> };

/** Terms, privacy, security and accessibility share one shape in messages/<language>/trust.json. */
export function PolicyPage({ id }: { id: PolicyId }) {
  const t = useTranslations("trust");
  const sections: Record<string, PolicySection> = useMessages().trust[id].sections;
  return (
    <TrustPage id={id} lead={t(`${id}.lead`)}>
      {Object.entries(sections).map(([key, section]) => (
        <Section key={key} title={section.title}>
          {section.text && <p>{section.text}</p>}
          {section.points && <Points items={Object.values(section.points)} />}
        </Section>
      ))}
      <p className="text-sm text-muted-foreground">{t("common.updated")}</p>
    </TrustPage>
  );
}
