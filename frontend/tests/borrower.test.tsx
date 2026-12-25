import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import BorrowerPage from "@/app/borrower/page";
import MonitoringPage from "@/app/monitoring/page";
import RemittancesPage from "@/app/remittances/page";
import SeasonalPage from "@/app/seasonal/page";
import type { BorrowerHome, Monitoring, RemittanceReport, SeasonReport } from "@/components/borrower/data";
import { Home } from "@/components/borrower/home";
import { MonitoringView } from "@/components/borrower/monitoring";
import { Remittances } from "@/components/borrower/remittances";
import { Seasonal } from "@/components/borrower/seasonal";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

const NAMES = ["borrower", "evidence", "lending", "shared"];
const messages = (locale: string) =>
  Object.fromEntries(NAMES.map((name) => [name, JSON.parse(readFileSync(`messages/${locale}/${name}.json`, "utf8"))]));

function show(children: React.ReactNode, locale: "bn" | "en" = "en") {
  const problems: string[] = [];
  const view = render(
    <NextIntlClientProvider locale={locale} messages={messages(locale)} timeZone="Asia/Dhaka" onError={(e) => problems.push(e.message)}>
      <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
    </NextIntlClientProvider>,
  );
  expect(problems).toEqual([]);
  return view;
}

const fetchMock = vi.fn<typeof fetch>();
beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

it.each([
  ["borrower", BorrowerPage],
  ["monitoring", MonitoringPage],
  ["seasonal", SeasonalPage],
  ["remittances", RemittancesPage],
])("the %s page says it changes no score, asks for the code, then sends it", async (_, Page) => {
  fetchMock.mockResolvedValue(new Response("{}", { status: 401 }));
  show(<Page />);
  expect(screen.getByText(/does not change any score/)).toBeVisible();
  expect(screen.getByLabelText("Access code")).toBeVisible();
  expect(fetchMock).not.toHaveBeenCalled();
  cleanup();
  sessionStorage.setItem("agrogami_access_code", "synthetic-code");
  show(<Page />);
  await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/borrower/applicants");
  expect(fetchMock.mock.calls[0][1]?.headers).toEqual({ "X-Agrogami-Token": "synthetic-code" });
});

const HOME: BorrowerHome = {
  as_of: "2026-12-25T00:00:00Z",
  window_days: 90,
  strength: "partial",
  checks: [
    { id: "coverage", passed: false, problems: [{ code: "missing_days", count: 13, dates: [{ first: "2026-12-12", last: "2026-12-24" }] }] },
    { id: "consistency", passed: true, problems: [] },
    { id: "arithmetic", passed: true, problems: [] },
  ],
  months: [{ month: "2026-12", complete: false, so_far: true, business: null, abroad: null, loan: "24000", out: "100.00" }],
};

it.each(["bn", "en"] as const)("home shows unknown money as unknown and never a score (%s)", (locale) => {
  const { container } = show(<Home home={HOME} />, locale);
  expect(container).toHaveTextContent(locale === "bn" ? "অজানা" : "Unknown");
  expect(container).toHaveTextContent(locale === "bn" ? "ঋণের টাকা, আয় নয়" : "Loan received, not income");
  expect(container).not.toHaveTextContent(/score|স্কোর/i);
});

const MONITORING: Monitoring = {
  as_of: "2026-12-25T00:00:00Z",
  loan: { lender: "SYN", amount: "24000", instalment: "2240", count: 12, paid_out_on: "2026-08-17", to_repay: "26880", repaid: "4480" },
  instalments: [
    { number: 3, due: "2026-11-15", status: "no_payment_found", paid_on: null, days_late: null, event_ids: [] },
    { number: 4, due: "2026-12-15", status: "unknown", paid_on: null, days_late: null, event_ids: [] },
  ],
  warnings: [
    { id: "missed_payment", status: "found", limits: { grace: 7 }, money: { instalment: "2240" }, counts: { number: 3, missed: 1 }, dates: { due: "2026-11-15" }, event_ids: ["a"], compared_ids: [] },
    { id: "records_stopped", status: "not_found", limits: { silent: 7 }, money: {}, counts: { days: 1 }, dates: {}, event_ids: [], compared_ids: [] },
  ],
};

it.each(["bn", "en"] as const)("a warning shows its records and what to ask (%s)", (locale) => {
  const { container } = show(<MonitoringView applicantId="x" report={MONITORING} />, locale);
  expect(container).toHaveTextContent(locale === "bn" ? "যা জিজ্ঞেস করবেন" : "What to ask");
  expect(screen.getByRole("button")).toHaveTextContent("(1)");
  expect(container).toHaveTextContent(locale === "bn" ? "জানা নেই: রেকর্ড নেই" : "Not known: records are missing");
});

const SEASON: SeasonReport = {
  as_of: "2026-12-25T00:00:00Z",
  status: "ready",
  full_months: 24,
  needed_months: 12,
  limits: { high: 150, usual: 75, short: 3 },
  months: [{ month: "2026-10", money_in: "3540", money_out: "6280", bar_percent: 6, season: "quiet", year_before: "3370", percent_of_year_before: 105, compared: "as_usual", event_ids: [] }],
  year_in: "221660",
  year_out: "128260",
  year_left: "93400",
  average_month: "18471.67",
  short_average: "19873.33",
};

it("a quiet month reads as usual, and a short history gives no comparison", () => {
  const { container } = show(<Seasonal applicantId="x" report={SEASON} />);
  expect(container).toHaveTextContent("As usual: 105% of the same month a year earlier");
  cleanup();
  const short = show(<Seasonal applicantId="x" report={{ ...SEASON, status: "not_enough_history", full_months: 3, months: [] }} />, "bn");
  expect(short.container).toHaveTextContent("টানা 12টি");
});

const ABROAD: RemittanceReport = {
  as_of: "2026-12-25T00:00:00Z",
  status: "found",
  limits: { regular: 80, sometimes: 40, months: 12 },
  regularity: "regular",
  months_with: 11,
  months_counted: 12,
  longest_gap: 1,
  usual_amount: "9100",
  smallest: "8500",
  largest: "9800",
  received: "100500",
  business: "221660",
  senders: [{ name: "SYN", country: "MY", basis: "transfer_service", transfers: 11, total: "100500" }],
  certainty: [{ level: "applicant_word", counted: false, total: "10000", event_ids: ["a"] }],
  months: [
    { month: "2026-08", complete: true, received: "0", bar_percent: 0 },
    { month: "2026-09", complete: false, received: null, bar_percent: 0 },
  ],
};

it.each(["bn", "en"] as const)("money from abroad is never added to business income (%s)", (locale) => {
  const { container } = show(<Remittances applicantId="x" report={ABROAD} />, locale);
  expect(container).toHaveTextContent(locale === "bn" ? "মালয়েশিয়া" : "Malaysia");
  expect(container).toHaveTextContent(locale === "bn" ? "টাকা আসেনি" : "No transfer");
  expect(container).toHaveTextContent(locale === "bn" ? "অজানা" : "Unknown");
  expect(container).not.toHaveTextContent("3,22,160");
});
