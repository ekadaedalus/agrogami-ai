"use client";

import { ArrowDown } from "lucide-react";
import { useFormatter, useTranslations } from "next-intl";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ApiError } from "@/lib/api";
import { type SystemStatus, usePublicCheck, useSystemStatus } from "./queries";

type Tone = "good" | "bad" | "idle";
type State = { tone: Tone; label: string; detail?: string };
type Check = { isPending: boolean; isError: boolean };

const TONES = {
  good: "border-chart-3 bg-card text-foreground",
  bad: "border-destructive bg-destructive/10 text-foreground",
  idle: "border-border bg-muted text-muted-foreground",
};

/** Digits stay Western in both languages, as elsewhere in the app. */
function useFigures() {
  const format = useFormatter();
  const t = useTranslations("operations");
  return {
    number: (value: number) => format.number(value, { numberingSystem: "latn", maximumFractionDigits: 1 }),
    ms: (value: number | null) =>
      value === null
        ? t("unknown")
        : t("ms", { value: format.number(value, { numberingSystem: "latn", maximumFractionDigits: 1 }) }),
    time: (value: string) =>
      format.dateTime(new Date(value), { dateStyle: "medium", timeStyle: "short", numberingSystem: "latn" }),
  };
}

function Node({ name, about, state }: { name: string; about: string; state: State }) {
  return (
    <div className="flex h-full flex-col gap-2 rounded-lg border bg-card p-4">
      <h3 className="font-semibold">{name}</h3>
      <p className="text-sm text-muted-foreground">{about}</p>
      <div className="mt-auto space-y-1 pt-1">
        <Badge variant="outline" className={`h-auto py-1 text-sm whitespace-normal ${TONES[state.tone]}`}>
          {state.label}
        </Badge>
        {state.detail && <p className="text-sm">{state.detail}</p>}
      </div>
    </div>
  );
}

function Arrow({ label }: { label: string }) {
  return (
    <p className="flex items-center justify-center gap-2 py-2 text-sm text-muted-foreground">
      <ArrowDown aria-hidden className="size-4 shrink-0" />
      {label}
    </p>
  );
}

function Diagram({ api, ready, data }: { api: Check; ready: Check; data?: SystemStatus }) {
  const t = useTranslations("operations");
  const { ms, time } = useFigures();
  const unknown: State = { tone: "idle", label: t("state.unknown") };
  const answer = (check: Check): State =>
    check.isPending
      ? { tone: "idle", label: t("state.checking") }
      : check.isError
        ? { tone: "bad", label: t("state.down") }
        : { tone: "good", label: t("state.working") };

  const cloudflare: State = !data
    ? unknown
    : data.host.through_cloudflare
      ? { tone: "good", label: t("cloudflare.used") }
      : { tone: "idle", label: t("cloudflare.notUsed") };
  const isPostgres = data?.database.kind === "postgresql";
  const database: State =
    ready.isPending || ready.isError || !data
      ? answer(ready)
      : {
          tone: isPostgres ? "good" : "idle",
          label: isPostgres ? t("state.working") : t("database.other", { kind: data.database.kind }),
          detail: `${data.database.kind} ${data.database.version} · ${ms(data.database.latency_ms)}`,
        };
  const worker: State = !data
    ? unknown
    : {
        tone: data.worker.state === "running" ? "good" : data.worker.state === "late" ? "bad" : "idle",
        label: t(`worker.${data.worker.state}`),
        detail: data.worker.last_check_at
          ? t("worker.last", { time: time(data.worker.last_check_at) })
          : undefined,
      };
  const place = !data
    ? [t("host.unknown")]
    : [
        data.host.azure === null ? t("host.unknown") : data.host.azure ? t("host.azure") : t("host.notAzure"),
        data.host.in_container ? t("host.container") : t("host.noContainer"),
      ];

  return (
    <div className="max-w-4xl">
      <p className="rounded-lg border bg-card p-4 text-center font-semibold">{t("visitor")}</p>
      <Arrow label="HTTPS" />
      <Node name={t("cloudflare.name")} about={t("cloudflare.about")} state={cloudflare} />
      <Arrow label={t("tunnel")} />
      <div className="rounded-xl border-2 border-dashed border-primary/40 p-3 sm:p-4">
        <h3 className="font-semibold">{t("host.name")}</h3>
        <ul className="mb-4 text-sm text-muted-foreground">
          {place.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <div className="grid gap-3 sm:grid-cols-2">
          <Node name={t("web.name")} about={t("web.about")} state={{ tone: "good", label: t("web.working") }} />
          <Node name={t("api.name")} about={t("api.about")} state={answer(api)} />
          <Node name={t("worker.name")} about={t("worker.about")} state={worker} />
          <Node name={t("database.name")} about={t("database.about")} state={database} />
        </div>
      </div>
    </div>
  );
}

function History({ data }: { data: SystemStatus }) {
  const t = useTranslations("operations");
  const { number, ms, time } = useFigures();
  if (data.worker.components.length === 0) return <NotRun>{t("history.notRun")}</NotRun>;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          {(["part", "latest", "time", "checks", "failed"] as const).map((column) => (
            <TableHead key={column}>{t(`history.${column}`)}</TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {data.worker.components.map((item) => (
          <TableRow key={item.component}>
            <TableCell>
              {item.component === "api" ? t("api.name") : item.component === "web" ? t("web.name") : item.component}
            </TableCell>
            <TableCell>
              {item.healthy ? t("state.working") : t("state.down")} · {ms(item.latency_ms)}
            </TableCell>
            <TableCell>{time(item.checked_at)}</TableCell>
            <TableCell>{number(item.checks_24h)}</TableCell>
            <TableCell>{number(item.failed_24h)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function LoadTest({ data }: { data: SystemStatus }) {
  const t = useTranslations("operations");
  const { number, ms, time } = useFigures();
  const { state, result } = data.load_test;
  if (!result) return <NotRun>{state === "unreadable" ? t("load.unreadable") : t("load.notRun")}</NotRun>;
  const facts = [
    [t("load.when"), time(result.started_at)],
    [t("load.visitors"), number(result.concurrency)],
    [t("load.requests"), number(result.requests)],
    [t("load.errors"), number(result.errors)],
    [t("load.rate"), number(result.successful_per_second)],
    [t("load.p50"), ms(result.p50_ms)],
    [t("load.p95"), ms(result.p95_ms)],
    [t("load.p99"), ms(result.p99_ms)],
    [t("load.database"), result.database ?? t("unknown")],
    [t("load.azure"), result.azure === null ? t("unknown") : result.azure ? t("yes") : t("no")],
    [t("load.container"), result.in_container === null ? t("unknown") : result.in_container ? t("yes") : t("no")],
  ];
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt className="text-sm text-muted-foreground">{name}</dt>
            <dd className="font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      {result.same_machine && <p className="text-sm text-muted-foreground">{t("load.sameMachine")}</p>}
      <Table>
        <TableHeader>
          <TableRow>
            {(["path", "requests", "errors", "p50", "p95"] as const).map((column) => (
              <TableHead key={column}>{t(`load.${column}`)}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {result.paths.map((item) => (
            <TableRow key={item.path}>
              <TableCell>
                <code>{item.path}</code>
              </TableCell>
              <TableCell>{number(item.requests)}</TableCell>
              <TableCell>{number(item.errors)}</TableCell>
              <TableCell>{ms(item.p50_ms)}</TableCell>
              <TableCell>{ms(item.p95_ms)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function NotRun({ children }: { children: React.ReactNode }) {
  return <p className="max-w-2xl border-l-4 border-ember pl-4">{children}</p>;
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export function SystemPage() {
  const t = useTranslations("operations");
  const { time } = useFigures();
  const [api, ready, status] = [usePublicCheck("/health"), usePublicCheck("/ready"), useSystemStatus()];
  // After a failed refresh the last answer is out of date, so it is not shown as if it were live.
  const data = status.isError ? undefined : status.data;
  const missing = status.isPending
    ? t("state.checking")
    : status.error instanceof ApiError && status.error.status === 401
      ? t("needsCode")
      : t("noDetails");

  return (
    <div className="space-y-10">
      <p className="max-w-2xl text-lg">{t("intro")}</p>
      <Section title={t("diagram")}>
        <Diagram api={api} ready={ready} data={data} />
        {data ? (
          <p className="text-sm text-muted-foreground">
            {t("since", { version: data.version, started: time(data.api_started_at), checked: time(data.checked_at) })}
          </p>
        ) : (
          <p role="status" className="max-w-2xl border-l-4 border-ember pl-4">
            {missing}
          </p>
        )}
      </Section>
      <Section title={t("history.title")}>{data ? <History data={data} /> : <p>{t("unknown")}</p>}</Section>
      <Section title={t("load.title")}>{data ? <LoadTest data={data} /> : <p>{t("unknown")}</p>}</Section>
      <Section title={t("limits.title")}>
        <ul className="max-w-2xl list-disc space-y-1 pl-5">
          <li>{t("limits.oneServer")}</li>
          <li>{t("limits.restart")}</li>
          <li>{t("limits.synthetic")}</li>
        </ul>
      </Section>
    </div>
  );
}
