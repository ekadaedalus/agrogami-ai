import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import DemoRoute from "@/app/demo/page";
import Home from "@/app/page";
import { ScoreReasons } from "@/components/demo/reasons";
import { STORIES, STORY_IDS } from "@/components/demo/steps";
import { NumberSourceView } from "@/components/evidence/number-source";
import type { NumberSource } from "@/components/evidence/data";
import { MenuLinks } from "@/components/site-menu";
import { FEATURES } from "@/lib/features";

const address = vi.hoisted(() => ({ query: "" }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/demo",
  useSearchParams: () => new URLSearchParams(address.query),
}));

const load = (locale: string, name: string) => JSON.parse(readFileSync(`messages/${locale}/${name}.json`, "utf8"));
const NAMES = ["shared", "evidence", "lending", "trust", "demo"];
const text = Object.fromEntries(NAMES.map((name) => [name, load("en", name)]));

function show(children: React.ReactNode, locale: "bn" | "en" = "en") {
  const messages = Object.fromEntries(NAMES.map((name) => [name, load(locale, name)]));
  return render(
    <NextIntlClientProvider locale={locale} timeZone="Asia/Dhaka" messages={messages as never}
      onError={(error) => { throw error; }}>
      <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
    </NextIntlClientProvider>,
  );
}

const source = (sms: string, statement: string): NumberSource => ({
  event: {
    event_id: "synthetic-event", time: "2026-12-18T03:40:00Z", kind: "RECEIPT", direction: "INFLOW", amount: sms, fee: "0.00",
    balance: "900.00", party: "SYN-CUST", provider: "SYNTHETIC", effect: sms === statement ? "money_in" : "review",
    review_reasons: [], source: "sms", in_statement: true,
  },
  sms: { status: "shown", provider: "SYNTHETIC", segments: [{ text: "SYNTHETIC: Receipt Tk ", field: null }, { text: sms, field: "amount" }] },
  statement: {
    status: "matched", generated: false,
    row: { source_id: "s", provider: "SYNTHETIC", index: 1, time: "2026-12-18T09:40:00+06:00", label: "Receipt", party: "SYN-CUST",
      money_out: null, money_in: statement, fee: "0.00", balance: "900.00", reference: "SYN1", adds_up: true },
    comparison: [{ field: "amount", sms, statement, agrees: sms === statement }],
  },
  changes: [],
});

const applicants = ["rahim", "abstention", "patterns", "statement"].map((key) => ({
  applicant_id: `id-${key}`, key, synthetic: true, status: "withheld", display_score: null, assessed_at: null, record_count: 1, review_count: 0,
}));
const reasons = {
  display_score: 658, window_days: 90,
  reasons: [
    { name: "net_external_cash_flow", unit: "taka", value: "88820.00", effect: "lowers_risk", share_percent: 60 },
    { name: "external_outflow_total", unit: "taka", value: null, effect: "raises_risk", share_percent: 40 },
  ],
} as const;

const fetchMock = vi.fn<typeof fetch>();
beforeEach(() => {
  address.query = "";
  Element.prototype.scrollIntoView = vi.fn();
  fetchMock.mockImplementation(async (url) => {
    const path = String(url);
    if (path.endsWith("/examples"))
      return Response.json([{ id: "matches", source: source("21500.00", "21500.00") }, { id: "changed", source: source("5000.00", "500.00") }]);
    if (path.endsWith("/applicants")) return Response.json(applicants);
    if (path.endsWith("/reasons")) return Response.json(reasons);
    return Response.json({}, { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

it("the home page turns a message into a checked record after one tap", async () => {
  show(<Home />);
  expect(screen.getByRole("link", { name: text.shared.features.demo.title })).toHaveAttribute("href", "/demo");
  expect(await screen.findByTestId("raw-sms")).toHaveTextContent("SYNTHETIC: Receipt Tk 21500.00");
  expect(screen.queryByText(text.evidence.source.statement)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: text.demo.home.check }));
  expect(screen.getByText(text.demo.home.result.matches)).toBeInTheDocument();
  expect(screen.getByText(text.evidence.source.statement)).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: text.demo.home.example.changed }));
  expect(screen.queryByText(text.evidence.source.statement)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: text.demo.home.check }));
  expect(screen.getByText(text.demo.home.result.changed)).toBeInTheDocument();
  expect(screen.getByText(text.evidence.source.disagree)).toBeInTheDocument();
});

it("the demo shows five cards without asking for a code, and the fifth only links", () => {
  show(<DemoRoute />);
  expect(screen.getAllByRole("listitem")).toHaveLength(5);
  expect(screen.queryByLabelText(text.lending.access.label)).toBeNull();
  for (const id of STORY_IDS)
    expect(screen.getByRole("link", { name: new RegExp(text.demo.cards[id].title) })).toHaveAttribute("href", `/demo?case=${id}`);
  expect(screen.getByRole("link", { name: text.demo.cards.real.open })).toHaveAttribute("href", "/real-records");
});

it("a story steps forward and back, and never sends an access code", async () => {
  sessionStorage.setItem("agrogami_access_code", "synthetic-code"); // someone who signed in elsewhere
  address.query = "case=scored";
  show(<DemoRoute />);
  expect(await screen.findByTestId("score")).toHaveTextContent("658");
  await userEvent.click(screen.getByRole("button", { name: text.demo.next }));
  const second = screen.getByRole("heading", { name: text.demo.steps.scored.sources.title });
  expect(second).toHaveFocus();
  await userEvent.click(screen.getByRole("button", { name: text.demo.back }));
  expect(screen.getByRole("heading", { name: text.demo.steps.scored.reasons.title })).toHaveFocus();
  await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(2));
  for (const [url, init] of fetchMock.mock.calls) {
    expect(String(url)).toMatch(/^\/api\/v1\/demo\//);
    expect(new Headers(init?.headers).has("X-Agrogami-Token")).toBe(false);
  }
});

it.each(["bn", "en"])("every step of every story has text in %s", (locale) => {
  const { steps } = load(locale, "demo");
  for (const id of STORY_IDS) {
    expect(Object.keys(steps[id])).toEqual(STORIES[id].steps.map(([name]) => name));
    expect([3, 4]).toContain(STORIES[id].steps.length);
  }
  expect(JSON.stringify(load(locale, "demo"))).not.toMatch(/fraud|cheat|fake|liar|criminal|প্রতারণা|প্রতারক|জালিয়াত|ফাঁকি/i);
});

it("shows an unknown value as unknown, and no score as no score", () => {
  show(<ScoreReasons result={{ ...reasons, reasons: [...reasons.reasons] }} />);
  expect(screen.getByText("Tk 88,820.00")).toBeInTheDocument();
  expect(screen.getByText(text.evidence.unknown)).toBeInTheDocument();
  cleanup();
  show(<ScoreReasons result={{ display_score: null, window_days: 90, reasons: [] }} />);
  expect(screen.getByText(text.demo.score.none)).toBeInTheDocument();
  expect(screen.queryByTestId("score")).toBeNull();
});

it("shows statement types in the reader's language, and an unknown type as printed", () => {
  const item = source("5000.00", "500.00");
  const row = item.statement.row!;
  show(<NumberSourceView source={item} />, "bn");
  const types = load("bn", "shared").transactionTypes;
  expect(screen.getAllByText(types.Receipt).length).toBeGreaterThan(0);
  expect(screen.queryByText("Receipt")).toBeNull();
  cleanup();
  show(<NumberSourceView source={{ ...item, statement: { ...item.statement, row: { ...row, label: "Something New" } } }} />, "bn");
  expect(screen.getByText("Something New")).toBeInTheDocument();
});

it("the menu marks pages that need a code and pages that are not built", () => {
  show(<MenuLinks />);
  for (const { href, state } of FEATURES) {
    const link = screen.getAllByRole("link").find((item) => item.getAttribute("href") === href)!;
    expect(link.textContent!.includes(text.shared.needsCode), href).toBe(state === "code");
    expect(link.textContent!.includes(text.shared.notBuiltShort), href).toBe(state === "notBuilt");
  }
});
