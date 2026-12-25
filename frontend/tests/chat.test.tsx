import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { readFileSync } from "node:fs";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import ChatPage from "@/app/chat/page";
import type { Answer } from "@/components/chat/data";

const messages = (locale: string) =>
  Object.fromEntries(
    ["chat", "evidence", "lending", "shared"].map((name) => [
      name,
      JSON.parse(readFileSync(`messages/${locale}/${name}.json`, "utf8")),
    ]),
  );

const START = {
  applicants: [
    { applicant_id: "id-rahim", key: "rahim" },
    { applicant_id: "id-sms", key: "abstention" },
  ],
  ai_ready: true,
  questions_per_minute: 5,
};
const T1 = {
  id: "T1",
  kind: "transaction" as const,
  event_id: "event-1",
  facts: [
    { name: "amount", value: "3150.00", unit: "money" as const },
    { name: "type", value: "RECEIPT", unit: "code" as const },
  ],
};
const A1 = { id: "A1", kind: "assessment" as const, event_id: null, facts: [{ name: "covered_days", value: "0", unit: "count" as const }] };
const ANSWER: Answer = {
  no_ai: null,
  outcome: "answered",
  statements: [{ text: "Tk 3,150 was received.", citations: ["T1"] }],
  records: [T1],
  match_count: 0,
  withheld: null,
  left_out: 0,
};

const fetchMock = vi.fn<typeof fetch>();
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

function serve(answer: () => Response, start: () => Response = () => json(START)) {
  fetchMock.mockImplementation(async (path) => {
    if (String(path).endsWith("/chat/applicants")) return start();
    if (String(path).endsWith("/chat/questions")) return answer();
    return json({}, 404);
  });
}

function show(locale: "bn" | "en" = "en") {
  sessionStorage.setItem("agrogami_access_code", "officer-code");
  render(
    <NextIntlClientProvider locale={locale} messages={messages(locale)} timeZone="Asia/Dhaka">
      <QueryClientProvider client={new QueryClient()}>
        <ChatPage />
      </QueryClientProvider>
    </NextIntlClientProvider>,
  );
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  fetchMock.mockReset();
  vi.unstubAllGlobals();
});

it("sends an example with the officer's code and opens the cited record", async () => {
  serve(() => json(ANSWER));
  show();
  await userEvent.click(await screen.findByRole("button", { name: "Was any payment reversed?" }));
  expect(await screen.findByText("Tk 3,150 was received.")).toBeInTheDocument();
  const [, options] = fetchMock.mock.calls.find(([path]) => String(path).endsWith("/questions"))!;
  expect(options?.headers).toMatchObject({ "X-Agrogami-Token": "officer-code" });
  expect(JSON.parse(String(options?.body))).toEqual({ applicant_id: "id-rahim", text: "Was any payment reversed?" });
  expect(screen.getByText("Tk 3,150.00")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Open the source of T1" }));
  await screen.findByRole("dialog");
  expect(fetchMock.mock.calls.some(([path]) => String(path) === "/api/v1/evidence/applicants/id-rahim/events/event-1/source")).toBe(true);
});

it("offers four example questions in both languages", async () => {
  for (const locale of ["en", "bn"] as const) {
    serve(() => json(ANSWER));
    show(locale);
    const title = await screen.findByText(messages(locale).chat.examples.title);
    expect(within(title.parentElement!).getAllByRole("button")).toHaveLength(4);
    cleanup();
  }
});

it.each(["no_key", "limit", "down", "unusable", "blocked"] as const)("says so when there is no AI answer: %s", async (reason) => {
  serve(() => json({ ...ANSWER, no_ai: reason, outcome: null, statements: [], match_count: 1 }));
  show();
  await userEvent.type(await screen.findByLabelText("Your question"), "What was received?");
  await userEvent.click(screen.getByRole("button", { name: "Ask" }));
  expect(await screen.findByText(messages("en").chat.noAi[reason])).toBeInTheDocument();
  expect(screen.getByText(/1 record matches .* No AI chose them/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Open the source of T1" })).toBeInTheDocument();
  expect(screen.queryByText(/Written by AI/)).not.toBeInTheDocument();
});

it("states a withheld score and why, and gives no opinion", async () => {
  serve(() =>
    json({ ...ANSWER, outcome: "decision", statements: [], records: [A1], withheld: { why: ["coverage"], covered_days: 0, record_id: "A1" } }),
  );
  show();
  await userEvent.type(await screen.findByLabelText("Your question"), "Should I approve?");
  await userEvent.click(screen.getByRole("button", { name: "Ask" }));
  expect(await screen.findByText(/The score is withheld/)).toBeInTheDocument();
  expect(screen.getByText("Why: the records do not cover every day of the period.")).toBeInTheDocument();
  expect(screen.getByText(/gives no opinion/)).toBeInTheDocument();
});

it("does not add that the records have no answer when the withheld reason is shown", async () => {
  const none = { ...ANSWER, outcome: "not_in_records" as const, statements: [], records: [A1] };
  const text = messages("en").chat.outcome.not_in_records;
  const ask = async () => {
    show();
    await userEvent.type(await screen.findByLabelText("Your question"), "What is the score?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
  };
  serve(() => json({ ...none, withheld: { why: ["coverage"], covered_days: 0, record_id: "A1" } }));
  await ask();
  expect(await screen.findByText(/The score is withheld/)).toBeInTheDocument();
  expect(screen.queryByText(text)).not.toBeInTheDocument();
  cleanup();
  serve(() => json(none));
  await ask();
  expect(await screen.findByText(text)).toBeInTheDocument();
});

it("scrolls to the question while it loads, then to its answer", async () => {
  const scrolled = vi.mocked(Element.prototype.scrollIntoView);
  let finish = () => {};
  serve(() => json(ANSWER));
  const answerNow = fetchMock.getMockImplementation()!;
  fetchMock.mockImplementation(async (path, init) => {
    if (String(path).endsWith("/questions")) await new Promise<void>((resolve) => (finish = resolve));
    return answerNow(path, init);
  });
  show();
  const example = await screen.findByRole("button", { name: "Was any payment reversed?" });
  scrolled.mockClear();
  await userEvent.click(example);
  const last = () => scrolled.mock.contexts.at(-1) as HTMLElement;
  const { waiting } = messages("en").chat;
  expect(within(last()).getByText(waiting)).toBeInTheDocument();
  expect(within(last()).getByRole("heading", { name: "Was any payment reversed?" })).toBeInTheDocument();
  finish();
  await screen.findByText("Tk 3,150 was received.");
  expect(within(last()).getByText("Tk 3,150 was received.")).toBeInTheDocument();
  expect(screen.queryByText(waiting)).not.toBeInTheDocument();
});

it.each([
  [429, "tooMany"],
  [422, "personal"],
  [403, "refused"],
  [503, "offline"],
])("explains error %d and keeps the question", async (status, key) => {
  serve(() => json({ detail: "server text" }, status));
  show();
  await userEvent.type(await screen.findByLabelText("Your question"), "What was received?");
  await userEvent.click(screen.getByRole("button", { name: "Ask" }));
  expect(await screen.findByText(messages("en").chat.problem[key])).toBeInTheDocument();
  expect(screen.getByLabelText("Your question")).toHaveValue("What was received?");
  expect(screen.queryByText("server text")).not.toBeInTheDocument();
});

it("asks for a code when the server refuses to work without one", async () => {
  serve(() => json({}), () => json({}, 401));
  show();
  expect(await screen.findByText(messages("en").chat.needsCode)).toBeInTheDocument();
});
