import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import AffordabilityPage from "@/app/affordability/page";
import ConsolePage from "@/app/console/page";
import GamingPage from "@/app/gaming/page";
import NextStepsPage from "@/app/next-steps/page";
import SourcesPage from "@/app/sources/page";
import SystemPage from "@/app/system/page";
import { Checks } from "@/components/evidence/checks";
import type { CheckReport, LedgerRow, NumberSource, SignalReport } from "@/components/evidence/data";
import { EvidenceBasePath } from "@/components/evidence/data";
import { formatFigure } from "@/components/evidence/format";
import { Loan } from "@/components/evidence/loan";
import { NumberSourceView } from "@/components/evidence/number-source";
import { Signals } from "@/components/evidence/signals";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

const messages = (locale: string) => ({
  lending: JSON.parse(readFileSync(`messages/${locale}/lending.json`, "utf8")),
  operations: JSON.parse(readFileSync(`messages/${locale}/operations.json`, "utf8")),
  evidence: JSON.parse(readFileSync(`messages/${locale}/evidence.json`, "utf8")),
  shared: JSON.parse(readFileSync(`messages/${locale}/shared.json`, "utf8")),
});

function show(children: React.ReactNode, locale: "bn" | "en" = "en") {
  return render(
    <NextIntlClientProvider locale={locale} messages={messages(locale)} timeZone="Asia/Dhaka">
      <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
    </NextIntlClientProvider>,
  );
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
  ["sources", SourcesPage, "/api/v1/evidence/applicants"],
  ["next steps", NextStepsPage, "/api/v1/evidence/applicants"],
  ["affordability", AffordabilityPage, "/api/v1/evidence/applicants"],
  ["patterns", GamingPage, "/api/v1/evidence/applicants"],
  ["console", ConsolePage, "/api/v1/evidence/applicants"],
  ["system", SystemPage, "/api/v1/operations/status"],
])("the %s page asks for the access code first, then sends it", async (_, Page, path) => {
  fetchMock.mockResolvedValue(new Response("{}", { status: 401 }));
  show(<Page />);
  expect(screen.getByLabelText("Access code")).toBeVisible();
  expect(fetchMock).not.toHaveBeenCalled();
  cleanup();
  sessionStorage.setItem("agrogami_access_code", "synthetic-code");
  show(<Page />);
  // The system page also asks the open /health and /ready addresses, which take no code.
  const protectedCalls = () => fetchMock.mock.calls.filter(([url]) => String(url).startsWith("/api/v1/"));
  await waitFor(() => expect(protectedCalls().length).toBeGreaterThan(0));
  for (const [url, init] of protectedCalls()) {
    expect(String(url)).toContain(path);
    expect(new Headers(init?.headers).get("X-Agrogami-Token")).toBe("synthetic-code");
  }
});

const record: LedgerRow = {
  event_id: "synthetic-event",
  time: "2026-12-18T03:40:00Z",
  kind: "RECEIPT",
  direction: "INFLOW",
  amount: "5000.00",
  fee: "0.00",
  balance: "900.00",
  party: "SYN-CUST",
  provider: "SYNTHETIC",
  effect: "review",
  review_reasons: ["BALANCE_INCONSISTENCY"],
  source: "sms",
  in_statement: true,
};
const row = {
  source_id: "s",
  provider: "SYNTHETIC",
  index: 1,
  time: "2026-12-18T09:40:00+06:00",
  label: "Receipt",
  party: "SYN-CUST",
  money_out: null,
  money_in: "500.00",
  fee: "0.00",
  balance: "900.00",
  reference: "SYN1",
  adds_up: true,
};
const source: NumberSource = {
  event: record,
  sms: {
    status: "shown",
    provider: "SYNTHETIC",
    segments: [
      { text: "SYNTHETIC: Receipt Tk ", field: null },
      { text: "5,000.00", field: "amount" },
      { text: ". Balance Tk ", field: null },
      { text: "900.00", field: "balance" },
    ],
  },
  statement: {
    status: "matched",
    generated: false,
    row,
    comparison: [{ field: "amount", sms: "5000.00", statement: "500.00", agrees: false }],
  },
  changes: [],
};

it("marks the exact SMS words and shows the disagreeing statement figure", async () => {
  show(<NumberSourceView source={source} />);
  expect(screen.getByTestId("sms-text")).toHaveTextContent("SYNTHETIC: Receipt Tk 5,000.00. Balance Tk 900.00");
  expect(screen.getByRole("button", { name: "5,000.00" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText("Tk 500.00")).toBeInTheDocument();
  expect(screen.getByText("SMS: Tk 5,000.00")).toBeInTheDocument();
  expect(screen.getByText("The SMS and the statement do not agree.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "900.00" }));
  expect(screen.getByText("Balance after").closest("div")).toHaveAttribute("data-active", "true");
  expect(screen.getByText("Money in").closest("div")).not.toHaveAttribute("data-active");
});

it("explains a missing SMS and a missing statement instead of leaving a gap", () => {
  show(
    <NumberSourceView
      source={{
        ...source,
        sms: { status: "changed", provider: null, segments: [] },
        statement: { status: "no_statement", generated: false, row: null, comparison: [] },
      }}
    />,
  );
  expect(screen.getByText(/no longer matches the record/)).toBeInTheDocument();
  expect(screen.getByText("No statement has been added for this applicant.")).toBeInTheDocument();
});

it("shows each check as pass or fail with a fix, in Bangla", () => {
  const report: CheckReport = {
    withheld: true,
    display_score: null,
    window_days: 90,
    model_unavailable: false,
    checks: [
      {
        id: "coverage",
        passed: false,
        problems: [{ code: "missing_days", count: 28, dates: [{ first: "2026-09-25", last: "2026-10-22" }], event_ids: [] }],
      },
      { id: "consistency", passed: true, problems: [] },
      { id: "arithmetic", passed: true, problems: [] },
    ],
  };
  show(<Checks applicantId="a" report={report} />, "bn");
  const text = messages("bn").evidence.checks;
  expect(screen.getAllByText(text.pass)).toHaveLength(2);
  expect(screen.getAllByText(text.fail)).toHaveLength(1);
  expect(screen.getByText(text.how.missing_days, { exact: false })).toBeInTheDocument();
  expect(screen.getByText(text.withheld)).toBeInTheDocument();
  expect(screen.getByText(/25 .*2026 – 22 .*2026/)).toBeInTheDocument();
});

it("says what the records show and never accuses the person", () => {
  const report: SignalReport = {
    window_days: 90,
    income: { received: "6000.00", not_counted: "0", counted: "6000.00", in_question: "6000.00", left: "0.00" },
    events: [record],
    rules: [
      {
        id: "balance_chain",
        status: "found",
        thresholds: {},
        groups: [
          {
            code: "statement_mismatch",
            event_ids: [record.event_id],
            figures: { sms: "5000.00", statement: "500.00" },
            statement_rows: [row],
          },
        ],
      },
      { id: "sudden_deposit", status: "not_enough_records", thresholds: { days: 14, multiple: 5, share: 25, earlier: 5 }, groups: [] },
    ],
  };
  show(<Signals report={report} />);
  expect(screen.getByText("The SMS says Tk 5,000.00. The statement says Tk 500.00.")).toBeInTheDocument();
  expect(screen.getByText("Not enough records")).toBeInTheDocument();
  expect(screen.getByText("What to ask")).toBeInTheDocument();
  const written = JSON.stringify([messages("en").evidence, messages("bn").evidence]);
  expect(written).not.toMatch(/fraud|cheat|fake|liar|criminal|প্রতারণা|প্রতারক|জালিয়াত|ফাঁকি/i);
});

const answer = (amount: string) => ({
  status: Number(amount) > 33257 ? "above" : "within",
  min_amount: "1000",
  max_amount: "200000",
  window_days: 90,
  failed_checks: [],
  instalment: "2800.00",
  limit: "3104.00",
  room: "304.00",
  largest_loan: "33257",
  steps: [{ id: "limit", expression: "7760 × 40%", value: "3104.00" }],
  cash_flow_event_ids: [],
});

it("sends the chosen amount to the server and shows the server's formula", async () => {
  fetchMock.mockImplementation(async (url) =>
    Response.json(answer(new URL(String(url), "http://test").searchParams.get("amount")!)),
  );
  const { container } = show(
    <EvidenceBasePath value="/api/v1/demo">
      <Loan applicantId="a" />
    </EvidenceBasePath>,
  );
  expect(await screen.findByText("7760 × 40%")).toBeInTheDocument();
  expect(String(fetchMock.mock.calls[0][0])).toMatch(/^\/api\/v1\/demo\/applicants\/a\/affordability\?amount=30000&/);
  // jsdom has no layout, so the slider library keeps its thumb hidden from role queries here.
  container.querySelector<HTMLInputElement>("input[type=range]")!.focus();
  await userEvent.keyboard("{ArrowRight}");
  await waitFor(() => expect(String(fetchMock.mock.lastCall?.[0])).toContain("amount=31000"));

  const exact = screen.getByRole("textbox", { name: "Exact amount" });
  await userEvent.clear(exact);
  await userEvent.type(exact, "40000");
  await waitFor(() => expect(screen.getAllByText("The instalment is above the limit.").length).toBeGreaterThan(0));
  const calls = fetchMock.mock.calls.length;
  await userEvent.type(exact, "00");
  expect(screen.getByText("Enter an amount from 1000 to 200000.")).toBeInTheDocument();
  await new Promise((done) => setTimeout(done, 400));
  expect(fetchMock.mock.calls.length).toBe(calls); // an impossible amount is never sent
});

it("shows no number when cash flow is not verified", async () => {
  fetchMock.mockResolvedValue(
    Response.json({
      ...answer("30000"),
      status: "unavailable",
      failed_checks: ["coverage"],
      instalment: null,
      limit: null,
      room: null,
      largest_loan: null,
      steps: [],
    }),
  );
  const { container } = show(<Loan applicantId="a" />);
  expect(await screen.findByText("Failed checks: Coverage.")).toBeInTheDocument();
  expect(within(container).getByRole("link", { name: "See what would fix this" })).toHaveAttribute("href", "/next-steps?applicant=a");
  expect(screen.queryByText("Monthly limit")).not.toBeInTheDocument();
});

it("shows a missing figure as unknown, never zero", () => {
  const text = { unknown: "Unknown", days: (count: string) => `${count} days` };
  expect(formatFigure({ unit: "taka", value: null }, "en", text)).toBe("Unknown");
  expect(formatFigure({ unit: "share", value: "0.5" }, "en", text)).toBe("50%");
});
