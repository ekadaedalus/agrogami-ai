import { useMessages, useTranslations } from "next-intl";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import card from "./model-card.json";
import { Points, Section, TrustPage } from "./layout";

type Text = ReturnType<typeof useTranslations<"trust.modelCard">>;
const spread = (value: { mean: string; sd: string }) => `${value.mean} ± ${value.sd}`;
const wrap = "whitespace-normal";

/** Numbers come from model-card.json, written by `python -m agrogami.trust.publish` from data/evaluation/report.json. */
export function ModelCard() {
  const t = useTranslations("trust.modelCard");
  const text = useMessages().trust.modelCard;
  const errors = [
    [t("recall"), spread(card.primary_metrics.recall)],
    [t("precision"), spread(card.primary_metrics.precision)],
    [t("accuracy"), spread(card.primary_metrics.accuracy)],
    [t("nobody"), card.flag_nobody_accuracy],
  ];
  const headline = [
    ["auc", t("headlineAuc"), card.primary_metrics.roc_auc, t("headlineAucHelp", { percent: card.auc_percent })],
    ["brier", t("headlineBrier"), card.primary_metrics.brier, t("headlineBrierHelp", { average: card.average_risk_brier })],
  ] as const;
  return (
    <TrustPage id="modelCard" lead={t("lead")}>
      <section aria-labelledby="synthetic" className="space-y-2 rounded-lg border-2 border-ember bg-card p-5">
        <p className="font-semibold">{t("name")}</p>
        <h2 id="synthetic" className="text-xl font-semibold">{t("warningTitle")}</h2>
        <p>{t("warning")}</p>
      </section>

      <Section title={t("headlineTitle")}>
        <dl className="grid gap-6 sm:grid-cols-2">
          {headline.map(([id, label, value, help]) => (
            <div key={id} className="space-y-1">
              <dt className="font-medium">{label}</dt>
              <dd className="text-3xl font-semibold tabular-nums">{spread(value)}</dd>
              <dd>{help}</dd>
            </div>
          ))}
        </dl>
        <p className="text-sm text-muted-foreground">{t("headlineNote")}</p>
      </Section>

      <Section title={t("purposeTitle")}><p>{t("purpose")}</p></Section>
      <Section title={t("dataTitle")}><p>{t("data")}</p></Section>

      <Section title={t("inputsTitle")}>
        <p>{t("inputs")}</p>
        <Table>
          <TableHeader>
            <TableRow><TableHead>{t("inputsColumn")}</TableHead><TableHead>{t("shareColumn")}</TableHead></TableRow>
          </TableHeader>
          <TableBody>
            {card.features.map(({ name, share }) => (
              <TableRow key={name}>
                <TableCell className={wrap}>{t(`features.${name}` as Parameters<Text>[0])}</TableCell>
                <TableCell className="tabular-nums">{share}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>

      <Section title={t("resultsTitle")}>
        <p>{t("aucHelp")}</p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className={wrap}>{t("modelColumn")}</TableHead>
              <TableHead className={wrap}>{t("aucColumn")}</TableHead>
              <TableHead className={wrap}>{t("seedColumn")}</TableHead>
              <TableHead className={wrap}>{t("brierColumn")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {card.models.map((model) => (
              <TableRow key={model.name}>
                <TableCell className={wrap}>
                  {t(`models.${model.name}` as Parameters<Text>[0])}
                  {model.name === card.primary_model && ` (${t("used")})`}
                </TableCell>
                <TableCell className="tabular-nums">{model.auc}</TableCell>
                <TableCell className="tabular-nums">{spread(model.seed_auc)}</TableCell>
                <TableCell className="tabular-nums">{model.brier}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        <p>{t("testSize", { rows: card.test_rows, defaults: card.test_defaults, seeds: card.seeds })}</p>
        <p>{t("similar")}</p>
      </Section>

      <Section title={t("errorsTitle")}>
        <dl className="divide-y border-y">
          {errors.map(([label, value]) => (
            <div key={label} className="flex justify-between gap-4 py-2">
              <dt>{label}</dt>
              <dd className="shrink-0 font-medium tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
        <p>{t("accuracyHelp", { model: card.primary_metrics.accuracy.mean, nobody: card.flag_nobody_accuracy })}</p>
        <p>{t("errorsHelp")}</p>
      </Section>

      <Section title={t("otherTitle")}>
        <p>{t("otherHelp")}</p>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className={wrap}>{t("groupColumn")}</TableHead>
              <TableHead className={wrap}>{t("defaultColumn")}</TableHead>
              <TableHead className={wrap}>{t("seedColumn")}</TableHead>
              <TableHead className={wrap}>{t("ruleColumn")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {card.datasets.map((data) => (
              <TableRow key={data.name}>
                <TableCell className={wrap}>{t(`groups.${data.name}` as Parameters<Text>[0])}</TableCell>
                <TableCell className="tabular-nums">{data.default_rate}</TableCell>
                <TableCell className="tabular-nums">{spread(data.auc)}</TableCell>
                <TableCell className="tabular-nums">{data.rule_auc}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>

      <Section title={t("limitsTitle")}><Points items={Object.values(text.limits)} /></Section>
      <Section title={t("fairnessTitle")}><p>{t("fairness")}</p></Section>
      <Section title={t("avoidTitle")}><Points items={Object.values(text.avoid)} /></Section>
    </TrustPage>
  );
}
