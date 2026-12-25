import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import AddEvidenceRoute from "@/app/add-evidence/page";
import SecondCountryRoute from "@/app/second-country/page";
import SignupRoute from "@/app/signup/page";
import { formatMoney, MAX_PDF_BYTES, type Report } from "@/components/channels/data";

const load = (locale: string, name: string) => JSON.parse(readFileSync(`messages/${locale}/${name}.json`, "utf8"));
const NAMES = ["shared", "evidence", "lending", "channels"];
const text = Object.fromEntries(NAMES.map((name) => [name, load("en", name)]));
const { report: words, evidence } = text.channels;

function show(children: React.ReactNode, locale: "bn" | "en" = "en") {
  const messages = Object.fromEntries(NAMES.map((name) => [name, load(locale, name)]));
  return render(
    <NextIntlClientProvider locale={locale} timeZone="Asia/Dhaka" messages={messages as never}
      onError={(error) => { throw error; }}>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        {children}
      </QueryClientProvider>
    </NextIntlClientProvider>,
  );
}

const row: Report["rows"][number] = {
  index: 0, currency: "BDT", time: "2026-11-03T09:15:00+06:00", kind: "RECEIPT", direction: "INFLOW", amount: "5000.00",
  fee: null, balance: "6200.00", party: "•••001", reference: "SAMPLE0001", adds_up: null, unclear: ["fee_not_stated"],
};
const report: Report = {
  adds_up: "no",
  rows: [row, { ...row, index: 1, kind: "PAYMENT", direction: "OUTFLOW", amount: "1350.00", balance: "9999.00", adds_up: false }],
  not_read: [{ index: 2, reason: "unknown_wording" }],
  totals: [{ currency: "BDT", money_in: "5000.00", money_out: "1350.00", not_counted: 0, adds_up: "no" }],
  statement: null,
  problems: [{ code: "balance_break", index: 1 }],
};

const fetchMock = vi.fn<typeof fetch>();
let answer: () => Response;
beforeEach(() => {
  answer = () => Response.json(report);
  fetchMock.mockImplementation(async (url) => {
    const path = String(url);
    if (path.endsWith("/samples/sms")) return Response.json([{ id: "matches", messages: ["made-up one", "made-up two"] }]);
    if (path.endsWith(".pdf")) return new Response("%PDF-", { headers: { "Content-Type": "application/pdf" } });
    return answer();
  });
  vi.stubGlobal("fetch", fetchMock);
  sessionStorage.setItem("agrogami_access_code", "synthetic-code");
});
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});
const calls = (path: string) => fetchMock.mock.calls.filter(([url]) => String(url).endsWith(path));

it("asks for the access code first", () => {
  sessionStorage.clear();
  show(<AddEvidenceRoute />);
  expect(screen.getByLabelText(text.lending.access.label)).toBeInTheDocument();
  expect(screen.queryByLabelText(evidence.pdf.label)).toBeNull();
});

it("a made-up SMS is checked, and changing the text removes the old answer", async () => {
  show(<AddEvidenceRoute />);
  await userEvent.click(await screen.findByRole("button", { name: text.channels.sample.matches }));
  expect(screen.getByLabelText(evidence.sms.label)).toHaveValue("made-up one\nmade-up two");
  await userEvent.click(screen.getByRole("button", { name: evidence.sms.check }));
  expect(await screen.findByText(words.verdict.no)).toBeInTheDocument();
  const [, init] = calls("/check/sms")[0];
  expect(JSON.parse(String(init?.body))).toEqual({ text: "made-up one\nmade-up two" });
  expect(new Headers(init?.headers).get("X-Agrogami-Token")).toBe("synthetic-code");

  expect(screen.getByText("Message 2: the balance does not follow from the record before it.")).toBeInTheDocument();
  expect(screen.getByText(words.breaks)).toBeInTheDocument();
  expect(screen.getAllByText(words.unclear.fee_not_stated)).toHaveLength(2);
  expect(screen.getByText(words.notRead.unknown_wording)).toBeInTheDocument();
  expect(screen.queryByText(/Fee Tk 0/)).toBeNull(); // a missing fee is never shown as zero

  await userEvent.type(screen.getByLabelText(evidence.sms.label), "x");
  expect(screen.queryByText(words.verdict.no)).toBeNull();
});

it("a made-up PDF goes through the same check as an upload, as raw bytes", async () => {
  answer = () => Response.json({ ...report, adds_up: "yes", problems: [], not_read: [], totals: [], rows: [row],
    statement: { period_start: "2026-11-01", period_end: "2026-11-30", printed_in: "7000.00", printed_out: null,
      counted_in: "7000.00", counted_out: "4892.00" } });
  show(<AddEvidenceRoute />, "bn");
  const bangla = load("bn", "channels");
  await userEvent.click(screen.getByRole("button", { name: bangla.evidence.pdf.matches }));
  expect(await screen.findByRole("status")).toHaveTextContent(bangla.report.verdict.yes);
  expect(screen.getByText("ছাপানো আছে: অজানা")).toBeInTheDocument();
  expect(screen.getByText("4,892.00 টাকা")).toBeInTheDocument();
  const [, init] = calls("/check/statement")[0];
  expect(new Headers(init?.headers).get("Content-Type")).toBe("application/pdf");
  expect(init?.body).not.toBeInstanceOf(FormData);
});

it.each([
  [413, "size"], [415, "type"], [422, "unreadable"], [423, "locked"], [401, "signedOut"], [500, "offline"],
])("explains status %i without the server's text", async (status, key) => {
  answer = () => Response.json({ detail: "private detail" }, { status });
  show(<AddEvidenceRoute />);
  fireEvent.change(screen.getByLabelText(evidence.pdf.label), {
    target: { files: [new File(["%PDF-"], "private-name.pdf", { type: "application/pdf" })] },
  });
  expect(await screen.findByText(evidence.error[key])).toBeInTheDocument();
  expect(document.body.textContent).not.toMatch(/private/);
});

it("a file over the limit is not sent", async () => {
  show(<AddEvidenceRoute />);
  const file = new File(["%PDF-"], "big.pdf", { type: "application/pdf" });
  Object.defineProperty(file, "size", { value: MAX_PDF_BYTES + 1 });
  fireEvent.change(screen.getByLabelText(evidence.pdf.label), { target: { files: [file] } });
  expect(await within(document.body).findByText(evidence.error.size)).toBeInTheDocument();
  expect(calls("/check/statement")).toHaveLength(0);
});

it("shillings and taka keep their own form", () => {
  expect(formatMoney("1234567.5", "KES", "bn")).toBe("KSh 1,234,567.50");
  expect(formatMoney("1234567.5", "BDT", "en")).toBe("Tk 12,34,567.50");
});

it("the second country needs no code and shows each currency on its own", async () => {
  sessionStorage.clear();
  const shilling = { ...row, currency: "KES", amount: "8000.00", balance: "9450.00" };
  const total = { money_out: "0.00", not_counted: 0, adds_up: "yes" };
  answer = () => Response.json([
    { id: "matches", messages: ["made-up shilling message"], report: { ...report, adds_up: "yes", problems: [], not_read: [],
      rows: [shilling], totals: [{ ...total, currency: "KES", money_in: "8000.00" }] } },
    { id: "two_currencies", messages: ["one", "two"], report: { ...report, adds_up: "yes", problems: [], not_read: [],
      rows: [shilling, { ...row, index: 1 }],
      totals: [{ ...total, currency: "KES", money_in: "8000.00" }, { ...total, currency: "BDT", money_in: "5000.00" }] } },
  ]);
  const { container } = show(<SecondCountryRoute />);
  expect(await screen.findByText("made-up shilling message")).toBeInTheDocument();
  expect(screen.queryByLabelText(text.lending.access.label)).toBeNull();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(container.textContent).not.toContain("Tk ");
  await userEvent.click(screen.getByRole("button", { name: text.channels.sample.two_currencies }));
  expect(container.querySelector("[data-currency=KES]")).toHaveTextContent("KSh 8,000.00");
  expect(container.querySelector("[data-currency=BDT]")).toHaveTextContent("Tk 5,000.00");
  expect(container.textContent).not.toContain("13,000");
});

async function fillSignUp() {
  await userEvent.type(screen.getByLabelText(text.channels.signup.name), "Example Lender");
  expect(screen.getByRole("button", { name: text.channels.signup.submit })).toBeDisabled();
  await userEvent.click(screen.getByRole("checkbox"));
  await userEvent.click(screen.getByRole("button", { name: text.channels.signup.submit }));
}

it("sign-up shows the key once, keeps it out of storage, and can try it", async () => {
  sessionStorage.clear();
  const words = text.channels.signup;
  const key = "agl_synthetic";
  const used: (string | null)[] = [];
  fetchMock.mockImplementation(async (url, init) => {
    const path = String(url);
    expect(path).not.toContain(key);
    used.push(new Headers(init?.headers).get("X-Agrogami-Token"));
    if (path.endsWith("/signup")) {
      expect(JSON.parse(String(init?.body))).toEqual({ name: "Example Lender", made_up_only: true });
      return Response.json({ name: "Example Lender", key, expires_at: "2027-01-07T00:00:00Z", reads_per_day: 100 });
    }
    if (path.endsWith("/trial")) return Response.json({ applicants: ["made-up"], reads_left: 100 });
    return Response.json({ reads_left: 99, data: { records: 12, money_in: null } });
  });
  show(<SignupRoute />);
  await fillSignUp();
  expect(await screen.findByLabelText(words.key)).toHaveValue(key);
  expect(screen.getByRole("heading", { name: words.ready })).toHaveFocus();
  await userEvent.click(screen.getByRole("button", { name: words.tryButton }));
  expect(await screen.findByText("The key works. Reads left today: 99")).toBeInTheDocument();
  expect(used).toEqual([null, key, key]);
  expect(JSON.stringify([{ ...sessionStorage }, { ...localStorage }, document.cookie])).not.toContain(key);
  cleanup();
  show(<SignupRoute />);
  expect(screen.queryByLabelText(words.key)).toBeNull();
});

it.each([[422, "name"], [429, "limit"], [503, "offline"]])("sign-up explains status %i", async (status, key) => {
  answer = () => Response.json({ detail: "private detail" }, { status });
  show(<SignupRoute />);
  await fillSignUp();
  expect(await screen.findByText(text.channels.signup.error[key])).toBeInTheDocument();
});
