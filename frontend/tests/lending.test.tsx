import { readFileSync } from "node:fs";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Brief, Desk } from "@/components/lending/data";
import { CaseBrief, LenderDesk } from "@/components/lending/desk";
import { SharePage } from "@/components/lending/share";
import { VerifyPassport } from "@/components/lending/verify";

const load = (name: string) => JSON.parse(readFileSync(`messages/en/${name}.json`, "utf8"));
const en = load("lending");
const messages = { lending: en, demo: load("demo"), evidence: load("evidence"), trust: load("trust") };
const CODE = "synthetic-code";
const APPLICANT = "00000000-0000-4000-8000-000000000001";
const fetchMock = vi.fn<typeof fetch>();

/** Answers by "METHOD path"; an unlisted request fails the test. */
function server(answers: Record<string, unknown>) {
  fetchMock.mockImplementation(async (path, init) => {
    const key = `${init?.method ?? "GET"} ${String(path).replace("/api/v1/lending", "")}`;
    if (!(key in answers)) throw new Error(`Unexpected request: ${key}`);
    const answer = answers[key];
    return typeof answer === "number" ? new Response("{}", { status: answer }) : Response.json(answer);
  });
}

function show(ui: React.ReactNode) {
  render(
    <NextIntlClientProvider locale="en" timeZone="Asia/Dhaka" messages={messages}>
      <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>
    </NextIntlClientProvider>,
  );
}

const summary = {
  records: 3, records_waiting: 0, first_record: null, last_record: null, window_days: 30, days_covered: 12,
  money_in: "1500.50", money_out: null, net: null, totals_complete: false, lowest_balance: null,
  checks: ["DAYS_MISSING" as const],
};
const brief: Brief = {
  applicant_id: APPLICANT, label: null, expires_at: "2027-01-01T00:00:00Z", entries: [], accesses: null,
  sections: { summary, assessment: { status: "INSUFFICIENT_EVIDENCE", as_of: null, score: null } },
};
const session: Desk = {
  role: "branch_manager", name: "guest", lender_name: "Demo Lender", can: ["request", "note", "decision"],
};

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

describe("sign-in", () => {
  it("asks for nothing before sign-in and keeps a refused code out of storage", async () => {
    server({ "GET /desk/session": 401 });
    show(<LenderDesk />);
    expect(fetchMock).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText(en.access.label), "wrong");
    await userEvent.click(screen.getByRole("button", { name: en.access.signIn }));
    expect(await screen.findByText(en.access.wrong)).toBeVisible();
    expect(sessionStorage.length).toBe(0);
  });

  it("keeps an accepted code in this tab only, and forgets it on sign-out", async () => {
    server({ "GET /desk/session": session, "GET /desk/cases": [] });
    show(<LenderDesk />);
    await userEvent.type(screen.getByLabelText(en.access.label), CODE);
    await userEvent.click(screen.getByRole("button", { name: en.access.signIn }));
    expect(await screen.findByText(/Demo Lender/)).toBeVisible();
    expect(localStorage.length).toBe(0);
    expect(document.cookie).not.toContain(CODE);
    for (const [path, init] of fetchMock.mock.calls) {
      expect(String(path)).not.toContain(CODE);
      expect(init?.headers).toMatchObject({ "X-Agrogami-Token": CODE });
    }
    await userEvent.click(screen.getByRole("button", { name: en.access.signOut }));
    expect(sessionStorage.length).toBe(0);
    expect(screen.getByLabelText(en.access.label)).toBeVisible();
  });
});

describe("sharing", () => {
  it("sends the chosen lender, sections and days, and stops sharing", async () => {
    sessionStorage.setItem("agrogami_access_code", CODE);
    const consent = {
      consent_id: "c1", lender_id: "l2", lender_name: "Second Lender", lender_trial: true, sections: ["summary"],
      expires_at: "2027-01-01T00:00:00Z", state: "active",
    };
    server({
      "GET /applicants": [{ applicant_id: APPLICANT, label: null }],
      "GET /lenders": [{ lender_id: "l1", name: "Demo Lender", trial: false }, { lender_id: "l2", name: "Second Lender", trial: true }],
      [`GET /applicants/${APPLICANT}/consents`]: [consent],
      [`GET /applicants/${APPLICANT}/requests`]: [],
      [`GET /applicants/${APPLICANT}/accesses`]: [],
      "POST /consents": consent,
      "POST /consents/c1/revoke": { ...consent, state: "revoked" },
    });
    show(<SharePage />);
    const submit = await screen.findByRole("button", { name: en.share.submit });
    expect(submit).toBeDisabled(); // no lender is chosen for the borrower
    await userEvent.click(screen.getByRole("radio", { name: /Second Lender/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: new RegExp(en.sections.reasons.name) }));
    await userEvent.click(screen.getByRole("radio", { name: "30 days" }));
    await userEvent.click(submit);
    await screen.findByText(en.share.done);
    const sent = fetchMock.mock.calls.find(([path, init]) => init?.method === "POST" && String(path).endsWith("/consents"));
    expect(JSON.parse(String(sent?.[1]?.body))).toEqual({
      applicant_id: APPLICANT, lender_id: "l2", sections: ["summary", "reasons"], days: 30,
    });
    await userEvent.click(screen.getByRole("button", { name: en.share.stop }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([path]) => String(path).endsWith("/consents/c1/revoke"))).toBe(true));
  });
});

describe("passport check", () => {
  const answer = { changed: null, issued_at: null, expires_at: null, file_checked: false };

  it.each(["valid", "expired", "revoked", "changed", "unconfirmed"] as const)("says %s in words", async (status) => {
    server({ "POST /passports/verify": { ...answer, status } });
    show(<VerifyPassport token="T" />);
    expect(await screen.findByRole("heading", { name: en.verify.status[status] })).toBeVisible();
    expect(fetchMock.mock.calls[0][1]?.headers).not.toHaveProperty("X-Agrogami-Token");
  });

  it("checks a file against the scanned QR, not against the code inside the file", async () => {
    server({ "POST /passports/verify": { ...answer, status: "changed", changed: "content" } });
    show(<VerifyPassport token="SCANNED" />);
    const file = new File([JSON.stringify({ passport: "INSIDE", content: { money: "9" } })], "p.json", { type: "application/json" });
    await userEvent.upload(screen.getByLabelText(en.verify.fileLabel), file);
    expect(await screen.findByText(en.verify.changed.content)).toBeVisible();
    const bodies = fetchMock.mock.calls.map(([, init]) => JSON.parse(String(init?.body)));
    expect(bodies.at(-1)).toEqual({ token: "SCANNED", content: '{"money":"9"}' });
  });
});

describe("case brief", () => {
  const open = (desk: Desk) => {
    sessionStorage.setItem("agrogami_access_code", CODE);
    show(<CaseBrief brief={brief} desk={desk} />);
  };

  it("shows unknown money as unknown and a withheld score as withheld", () => {
    open(session);
    expect(screen.getByText("Tk 1,500.50")).toBeVisible();
    expect(within(screen.getByText(en.facts.out).parentElement!).getByText(en.unknown)).toBeVisible();
    expect(screen.getByText(en.assessment.withheld)).toBeVisible();
    expect(screen.queryByText(/Tk 0/)).toBeNull();
  });

  it("shows what moved the score with the not-a-cause note, only when the borrower shared the reasons", () => {
    const measures = [
      { name: "inflow_cv" as const, unit: "share" as const, value: "0.62", effect: "lowers_risk" as const, share_percent: 60 },
      { name: "external_inflow_total" as const, unit: "taka" as const, value: "250000.00", effect: "raises_risk" as const, share_percent: 40 },
    ];
    const withReasons = (found: typeof measures) => ({
      ...brief, sections: { ...brief.sections, reasons: { reasons: [], window_days: 90, measures: found } },
    });
    show(<CaseBrief brief={withReasons(measures)} desk={session} />);
    expect(screen.getByText(messages.trust.modelCard.features.inflow_cv)).toBeVisible();
    expect(screen.getByText("Tk 2,50,000.00")).toBeVisible();
    expect(screen.getByText(messages.demo.score.note)).toBeVisible();
    expect(screen.queryByText(en.desk.noReasons)).toBeNull();
    cleanup();
    show(<CaseBrief brief={withReasons([])} desk={session} />);
    expect(screen.getByText(en.desk.noReasons)).toBeVisible();
    cleanup();
    show(<CaseBrief brief={brief} desk={session} />);
    expect(screen.queryByText(messages.demo.score.note)).toBeNull();
    expect(screen.getByText(en.desk.notShared.replace("{section}", en.sections.reasons.name))).toBeVisible();
  });

  it("scrolls to an application when it opens, and again when it is already open", async () => {
    const scrolled = vi.mocked(Element.prototype.scrollIntoView);
    sessionStorage.setItem("agrogami_access_code", CODE);
    server({
      "GET /desk/session": session,
      "GET /desk/cases": [{ applicant_id: APPLICANT, label: null, state: "active", expires_at: "2027-01-01T00:00:00Z" }],
      [`GET /desk/cases/${APPLICANT}`]: brief,
    });
    show(<LenderDesk />);
    const button = await screen.findByRole("button", { name: en.desk.open });
    scrolled.mockClear();
    await userEvent.click(button);
    await screen.findByText(en.desk.briefNote);
    const last = () => within(scrolled.mock.contexts.at(-1) as HTMLElement);
    expect(last().getByText(en.desk.briefNote)).toBeInTheDocument();
    const before = scrolled.mock.calls.length;
    await userEvent.click(button);
    expect(scrolled.mock.calls.length).toBe(before + 1);
  });

  it("offers decisions to managers, notes to field officers and nothing to auditors", () => {
    open(session);
    expect(screen.getByRole("radio", { name: en.entryKind.decision })).toBeVisible();
    cleanup();
    open({ ...session, role: "field_officer", can: ["request", "note"] });
    expect(screen.queryByRole("radio", { name: en.entryKind.decision })).toBeNull();
    expect(screen.getByRole("button", { name: en.desk.save })).toBeVisible();
    cleanup();
    open({ ...session, role: "auditor", can: [] });
    expect(screen.queryAllByRole("textbox")).toEqual([]);
    expect(screen.getByText(en.desk.readOnly)).toBeVisible();
  });
});
