import { readFileSync } from "node:fs";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SystemPage } from "@/components/operations/system-page";

const text = (locale: string) => JSON.parse(readFileSync(`messages/${locale}/operations.json`, "utf8"));
const bn = text("bn");
const now = "2026-12-24T06:00:00Z";
const status = {
  checked_at: now,
  version: "0.0.0-synthetic",
  api_started_at: now,
  host: { in_container: false, azure: null, through_cloudflare: false },
  database: { kind: "sqlite", version: "3.50", latency_ms: 0.4 },
  worker: { state: "not_run", last_check_at: null, components: [] },
  load_test: { state: "not_run", result: null },
};

function open(answers: Record<string, () => Response>) {
  vi.stubGlobal("fetch", vi.fn(async (path: string) => answers[path]()));
  render(
    <NextIntlClientProvider locale="bn" timeZone="Asia/Dhaka" messages={{ operations: bn }}>
      <QueryClientProvider client={new QueryClient()}>
        <SystemPage />
      </QueryClientProvider>
    </NextIntlClientProvider>,
  );
}
const ok = () => Response.json({});
const answers = (body: unknown) => ({
  "/health": ok,
  "/ready": ok,
  "/api/v1/operations/status": () => Response.json(body),
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("system page", () => {
  it("says what has not run instead of showing the plan as real", async () => {
    open(answers(status));
    expect(await screen.findByText(bn.load.notRun)).toBeVisible();
    expect(screen.getByText(bn.history.notRun)).toBeVisible();
    expect(screen.getByText(bn.worker.not_run)).toBeVisible();
    expect(screen.getByText(bn.database.other.replace("{kind}", "sqlite"))).toBeVisible();
    expect(screen.getByText(bn.host.unknown)).toBeVisible();
  });

  it("shows a stored load test, and an unknown time as unknown rather than zero", async () => {
    const path = { path: "/ready", requests: 1234, errors: 1234, p50_ms: null, p95_ms: null };
    const result = {
      started_at: now, duration_seconds: 10, concurrency: 7, requests: 1234, errors: 1234, successful_per_second: 0,
      p50_ms: null, p95_ms: null, p99_ms: null, paths: [path], same_machine: true, database: "postgresql",
      in_container: true, azure: true,
    };
    open(answers({ ...status, load_test: { state: "available", result } }));
    expect(await screen.findByText(bn.load.sameMachine)).toBeVisible();
    expect(screen.getAllByText("1,234").length).toBeGreaterThan(0);
    expect(screen.getAllByText(bn.unknown).length).toBeGreaterThanOrEqual(5);
    expect(screen.queryByText(/^0 /)).toBeNull();
  });

  it("without an access code still shows the public checks and claims nothing else", async () => {
    open({
      "/health": ok,
      "/ready": () => new Response(null, { status: 503 }),
      "/api/v1/operations/status": () => new Response(null, { status: 401 }),
    });
    expect(await screen.findByText(bn.needsCode)).toBeVisible();
    expect(await screen.findByText(bn.state.down)).toBeVisible();
    expect(screen.getByText(bn.state.working)).toBeVisible();
    expect(screen.queryByText(bn.load.notRun)).toBeNull();
  });
});
