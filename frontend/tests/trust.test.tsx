import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it, vi } from "vitest";
import RealRecordsPage from "@/app/real-records/page";
import { PolicyPage } from "@/components/trust/layout";
import { ModelCard } from "@/components/trust/model-card";
import card from "@/components/trust/model-card.json";
import { Pitch } from "@/components/trust/pitch";
import pitch from "@/components/trust/pitch.json";
import { Safeguards } from "@/components/trust/safeguards";
import { Status, StatusTable } from "@/components/trust/status-table";
import status from "@/components/trust/status.json";
import type { Locale } from "@/i18n/config";
import { FEATURES } from "@/lib/features";

const load = (locale: Locale, name: string) => JSON.parse(readFileSync(`messages/${locale}/${name}.json`, "utf8"));

function show(page: React.ReactNode, locale: Locale = "en") {
  const messages = { shared: load(locale, "shared"), trust: load(locale, "trust"), lending: load(locale, "lending") };
  return render(
    <NextIntlClientProvider locale={locale} timeZone="Asia/Dhaka" messages={messages as never}
      onError={(error) => { throw error; }}>
      <QueryClientProvider client={new QueryClient()}>{page}</QueryClientProvider>
    </NextIntlClientProvider>,
  );
}
const answer = (response: Response) => vi.stubGlobal("fetch", vi.fn<typeof fetch>().mockResolvedValue(response));

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

describe.each(["bn", "en"] as const)("in %s", (locale) => {
  it("every page renders with one main heading", () => {
    answer(Response.json({ published: false, totals: null }));
    const pages = [<ModelCard key="m" />, <Pitch key="p" />, <StatusTable key="s" />, <Safeguards key="g" />,
      ...(["terms", "privacy", "security", "accessibility"] as const).map((id) => <PolicyPage key={id} id={id} />)];
    for (const page of pages) {
      show(page, locale);
      expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
      cleanup();
    }
  });

  it("only the status and accessibility pages say, once each, that the Bangla was reviewed", () => {
    answer(Response.json({ published: false, totals: null }));
    const { reviewed } = load(locale, "trust").common;
    expect(reviewed).toMatch(/25 (December|ডিসেম্বর) 2026/);
    const pages: [React.ReactNode, number][] = [[<StatusTable key="s" />, 1], [<PolicyPage key="a" id="accessibility" />, 1],
      [<ModelCard key="m" />, 0], [<Pitch key="p" />, 0], [<Safeguards key="g" />, 0],
      ...(["terms", "privacy", "security"] as const).map((id): [React.ReactNode, number] => [<PolicyPage key={id} id={id} />, 0])];
    for (const [page, times] of pages) {
      show(page, locale);
      expect(screen.queryAllByText(reviewed)).toHaveLength(times);
      cleanup();
    }
  });
});

it("the model card says the results are synthetic before it shows any", () => {
  const { container } = show(<ModelCard />);
  const text = container.textContent!;
  expect(text.indexOf("These results are synthetic")).toBeGreaterThan(-1);
  expect(text.indexOf("These results are synthetic")).toBeLessThan(text.indexOf(card.models[0].auc));
});

it("the model card leads with AUC and Brier, then explains accuracy and still shows it", () => {
  const { container } = show(<ModelCard />);
  const text = container.textContent!;
  const { roc_auc, brier: brierScore, accuracy: right } = card.primary_metrics;
  const [auc, brier, accuracy, nobody] = [roc_auc.mean, brierScore.mean, right.mean, card.flag_nobody_accuracy].map(
    (figure) => text.indexOf(figure));
  expect(Math.min(auc, brier, accuracy, nobody)).toBeGreaterThan(-1);
  expect(Math.max(auc, brier)).toBeLessThan(Math.min(accuracy, nobody));
});

describe("real records", () => {
  const entry = {
    messages: [{ time: "2026-03-05T14:07:00+06:00", text: "You have received Tk 1,250.50 from Person 1.", differs: ["amount"] }],
    row: { time: "2026-03-05T14:07:30+06:00", label: "Send Money", party: { kind: "person", number: 1 }, money_out: null,
      money_in: "1250.50", fee: null, balance: "1300.75" },
  };
  const records = { generated_at: "2026-12-24T06:00:00Z", left_out: { codes: 2, messages: 1, rows: 0 },
    entries: [entry, { messages: [{ ...entry.messages[0], text: "Only an SMS", differs: null }], row: null }] };

  it("asks for nothing before sign-in", () => {
    answer(Response.json({ published: true, records }));
    show(<RealRecordsPage />);
    expect(screen.getByLabelText("Access code")).toBeVisible();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("shows the masked message beside its statement row, and an unknown fee as unknown", async () => {
    sessionStorage.setItem("agrogami_access_code", "synthetic-code");
    answer(Response.json({ published: true, records }));
    show(<RealRecordsPage />);
    expect(await screen.findByText("You have received Tk 1,250.50 from Person 1.")).toBeVisible();
    expect(vi.mocked(fetch).mock.calls[0][0]).toBe("/api/v1/trust/real-records");
    const headers = new Headers(vi.mocked(fetch).mock.calls[0][1]?.headers);
    expect(headers.get("X-Agrogami-Token")).toBe("synthetic-code");
    expect(screen.getByText("Tk 1,250.50")).toBeVisible();
    const text = load("en", "trust").realRecords;
    expect(screen.getByText(text.unknown)).toBeVisible();
    await userEvent.selectOptions(screen.getByLabelText(text.filter), "smsOnly");
    expect(screen.getByText("Only an SMS")).toBeVisible();
    expect(screen.queryByText("Tk 1,250.50")).toBeNull();
  });

  it("shows the type of a statement row in Bangla", async () => {
    sessionStorage.setItem("agrogami_access_code", "synthetic-code");
    answer(Response.json({ published: true, records }));
    show(<RealRecordsPage />, "bn");
    expect(await screen.findByText(load("bn", "shared").transactionTypes["Send Money"])).toBeVisible();
    expect(screen.queryByText("Send Money")).toBeNull();
  });

  it.each([
    ["off", () => Response.json({ published: false, records: null })],
    ["adminOnly", () => Response.json({}, { status: 403 })],
    ["invalid", () => Response.json({}, { status: 503 })],
  ])("says so when it is %s", async (key, response) => {
    sessionStorage.setItem("agrogami_access_code", "synthetic-code");
    answer(response());
    show(<RealRecordsPage />);
    expect(await screen.findByText(load("en", "trust").realRecords[key])).toBeVisible();
  });
});

describe("real totals", () => {
  it.each([
    ["nothing is published", () => Response.json({ published: false, totals: null })],
    ["the public server asks for an access code", () => Response.json({}, { status: 401 })],
  ])("says not published yet when %s", async (_, response) => {
    answer(response());
    show(<Safeguards />);
    await vi.waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(await screen.findByText("Not published yet")).toBeVisible();
    expect(screen.queryByText("People who agreed")).toBeNull();
  });

  it("shows a fault as a fault", async () => {
    answer(Response.json({}, { status: 503 }));
    show(<Safeguards />);
    expect(await screen.findByText("The totals could not be read")).toBeVisible();
  });

  it("shows counts on the owner's computer", async () => {
    answer(Response.json({ published: true, totals: { generated_at: "2026-12-24T06:00:00Z", people: 2, records: 1234,
      transactions: 9, accepted: 6, needs_review: 3, rejected: 0, records_without_transaction: 1 } }));
    show(<Safeguards />);
    expect(await screen.findByText("1,234")).toBeVisible();
    expect(screen.getByText("Counted on December 24, 2026")).toBeVisible();
  });
});

describe("pitch", () => {
  it("links every source over https and uses each one", () => {
    const { container } = show(<Pitch />);
    const links = new Set([...container.querySelectorAll("a")].map((link) => link.getAttribute("href")));
    for (const { url } of Object.values(pitch.sources)) {
      expect(url).toMatch(/^https:\/\//);
      expect(links).toContain(url);
    }
  });
});

it.each(["bn", "en"] as const)("no text shown in %s says TODO", (locale) => {
  const texts = ["shared", "evidence", "lending", "operations", "trust", "demo"].map((name) => load(locale, name));
  expect(JSON.stringify([texts, status])).not.toContain("TODO");
});

describe("status", () => {
  it("has valid rows, unique ids and links to pages that exist", () => {
    const { items } = Status.parse(status);
    expect(new Set(items.map((item) => item.id)).size).toBe(items.length);
    const pages = FEATURES.map((feature) => feature.href);
    for (const item of items) if (item.page) expect(pages).toContain(item.page);
  });

  it("shows one row and one worded status for each item", () => {
    show(<StatusTable />);
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(status.items.length);
    for (const row of rows) expect(row).toHaveTextContent(/Working|Partly working|Not built/);
  });
});
