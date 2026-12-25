import { CircleCheckIcon, CircleDashedIcon, CircleIcon } from "lucide-react";
import Link from "next/link";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { z } from "zod";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { TrustPage } from "./layout";
import data from "./status.json";

const Text = z.tuple([z.string().min(1), z.string().min(1)]);

/** To update the table, edit status.json only. Each text is [name, explanation]. */
export const Status = z.object({
  checked: z.iso.date(),
  items: z.array(
    z.strictObject({
      id: z.string(),
      state: z.enum(["working", "partial", "not_built"]),
      page: z.string().startsWith("/").nullable(),
      en: Text,
      bn: Text,
    }),
  ),
});
export type State = z.infer<typeof Status>["items"][number]["state"];

const ICONS: Record<State, { icon: typeof CircleIcon; colour: string }> = {
  working: { icon: CircleCheckIcon, colour: "text-chart-3" },
  partial: { icon: CircleDashedIcon, colour: "text-ember" },
  not_built: { icon: CircleIcon, colour: "text-muted-foreground" },
};

export function StatusTable() {
  const t = useTranslations("trust.status");
  const format = useFormatter();
  const locale = useLocale();
  const { checked, items } = Status.parse(data);
  const count = (state: State) => items.filter((item) => item.state === state).length;
  return (
    <TrustPage id="status" lead={t("lead")}>
      <div className="space-y-2">
        <p className="font-medium">
          {t("count", { working: count("working"), partial: count("partial"), notBuilt: count("not_built") })}
        </p>
        <p>{t("meaning")}</p>
        <p className="text-muted-foreground">
          {t("checked", { date: format.dateTime(new Date(checked), { dateStyle: "long", numberingSystem: "latn" }) })}
        </p>
      </div>
      <Table>
        <TableHeader>
          <TableRow><TableHead>{t("itemColumn")}</TableHead><TableHead>{t("stateColumn")}</TableHead></TableRow>
        </TableHeader>
        <TableBody>
          {items.map(({ id, state, page, ...text }) => {
            const { icon: Icon, colour } = ICONS[state];
            const [name, detail] = text[locale];
            return (
              <TableRow key={id}>
                <TableCell className="py-3 align-top whitespace-normal">
                  <span className="font-medium">
                    {page ? <Link href={page} className="underline underline-offset-4">{name}</Link> : name}
                  </span>
                  <span className="block text-muted-foreground">{detail}</span>
                </TableCell>
                <TableCell className="py-3 align-top whitespace-normal">
                  <span className="flex gap-1.5">
                    <Icon aria-hidden className={`mt-0.5 size-4 shrink-0 ${colour}`} />
                    {t(`states.${state}`)}
                  </span>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </TrustPage>
  );
}
