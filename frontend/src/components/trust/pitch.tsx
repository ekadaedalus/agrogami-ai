import { useLocale, useMessages, useTranslations } from "next-intl";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { formatTaka } from "@/lib/format";
import costs from "./costs.json";
import { Points, Section, Todo, TrustPage } from "./layout";
import pitch from "./pitch.json";

export type SourceId = keyof typeof pitch.sources;

function Sources({ ids }: { ids: SourceId[] }) {
  const t = useTranslations("trust.common");
  return (
    <span className="block text-sm text-muted-foreground">
      {t("source")}:{" "}
      {ids.map((id, index) => (
        <span key={id}>
          {index > 0 && "; "}
          <a href={pitch.sources[id].url} className="underline underline-offset-4" rel="noreferrer" target="_blank">
            {pitch.sources[id].name}
          </a>
        </span>
      ))}
    </span>
  );
}

const sourced = (text: string, ...ids: SourceId[]) => <>{text}<Sources ids={ids} /></>;

/** Outside figures link to pitch.json. Calculated figures come from costs.json (`python -m agrogami.trust.publish`). */
export function Pitch() {
  const t = useTranslations("trust.pitch");
  const text = useMessages().trust.pitch;
  const locale = useLocale();
  const taka = (amount: string) => formatTaka(amount, locale);
  const rivals = [
    ["nano", ["nano", "nanoData"]],
    ["dana", ["dana"]],
    ["community", ["community"]],
    ["bureaus", ["microsave"]],
  ] as const;
  return (
    <TrustPage id="pitch" lead={t("lead")}>
      <p className="text-muted-foreground">{t("todoHelp")}</p>

      <Section title={t("problemTitle")}>
        <Points items={[
          sourced(t("problem.unserved"), "adb"),
          sourced(t("problem.gap"), "ifc"),
          sourced(t("problem.invisible"), "microsave"),
        ]} />
      </Section>

      <Section title={t("solutionTitle")}><Points items={Object.values(text.solution)} /></Section>

      <Section title={t("marketTitle")}>
        <Points items={[
          sourced(t("market.lenders"), "mraCount"),
          sourced(t("market.borrowers"), "mraCount"),
          t("market.size", { amount: taka(costs.one_assessment_each) }),
        ]} />
        <Todo>{t("marketTodo")}</Todo>
      </Section>

      <Section title={t("priceTitle")}>
        <p>{t("price", { price: taka(costs.price) })}</p>
        <p>{sourced(t("priceCompare"), "cib")}</p>
      </Section>

      <Section title={t("costTitle")}>
        <p>
          {sourced(
            t("costIntro", { hourly: costs.vm_usd_per_hour, rate: costs.taka_per_usd, monthly: taka(costs.hosting_per_month) }),
            "azure",
            "rate",
          )}
        </p>
        <Table>
          <TableCaption>{t("costCaption")}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead className="whitespace-normal">{t("volumeColumn")}</TableHead>
              <TableHead className="whitespace-normal">{t("hostingColumn")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {costs.volumes.map((row) => (
              <TableRow key={row.assessments}>
                <TableCell className="tabular-nums">{row.assessments.toLocaleString("en-IN")}</TableCell>
                <TableCell className="tabular-nums">{taka(row.hosting_each)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <Todo>{t("costTodo")}</Todo>
      </Section>

      <Section title={t("rivalsTitle")}>
        {rivals.map(([id, sources]) => (
          <div key={id}>
            <h3 className="font-semibold">{t(`rivals.${id}.name`)}</h3>
            <p>{sourced(t(`rivals.${id}.text`), ...sources)}</p>
          </div>
        ))}
        <p>{t("difference")}</p>
      </Section>

      <Section title={t("tractionTitle")}><Points items={Object.values(text.traction)} /></Section>

      <Section title={t("startTitle")}>
        <Points ordered items={Object.values(text.start)} />
        <p>{t("startNote")}</p>
        <p>
          {t("contact")}{" "}
          <a href={`mailto:${pitch.contact}`} className="break-all underline underline-offset-4">{pitch.contact}</a>
        </p>
      </Section>
    </TrustPage>
  );
}
