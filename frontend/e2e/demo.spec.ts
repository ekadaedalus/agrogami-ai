import { readFileSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";

/** Needs the API on port 8000. It passes with local demo mode on or off, because nothing here signs in. */
const load = (name: string) => JSON.parse(readFileSync(`messages/bn/${name}.json`, "utf8"));
const [demo, evidence, shared, lending] = ["demo", "evidence", "shared", "lending"].map(load);

test.use({ viewport: { width: 360, height: 740 }, hasTouch: true });

/** Records every call to the API, and fails on a page error or a page wider than the phone. */
function watch(page: Page) {
  const calls: string[] = [];
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
  page.on("request", (request) => {
    const { pathname } = new URL(request.url());
    if (!pathname.startsWith("/api/")) return;
    calls.push(pathname);
    if (request.headers()["x-agrogami-token"] !== undefined) problems.push(`a code was sent to ${pathname}`);
    if (request.method() !== "GET") problems.push(`${request.method()} ${pathname}`);
  });
  return async () => {
    expect(calls.length).toBeGreaterThan(0);
    for (const path of calls) expect(path).toMatch(/^\/api\/v1\/demo\//);
    expect(problems).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
    await expect(page.getByLabel(lending.access.label)).toHaveCount(0);
  };
}
const step = (page: Page, story: string, name: string) =>
  expect(page.getByRole("heading", { name: demo.steps[story][name].title })).toBeVisible();
const next = (page: Page) => page.getByRole("button", { name: demo.next }).tap();
const openCard = async (page: Page, story: string) => {
  await page.goto("/demo");
  await page.getByRole("link", { name: demo.cards[story].title }).tap();
};

test("the first screen checks a message and leads to the demo", async ({ page }) => {
  const done = watch(page);
  await page.goto("/");
  await expect(page.getByTestId("raw-sms")).toContainText("21,500.00");
  await page.getByRole("button", { name: demo.home.example.changed }).tap();
  await page.getByRole("button", { name: demo.home.check }).tap();
  await expect(page.getByText(demo.home.result.changed)).toBeVisible();
  await expect(page.getByText(evidence.source.disagree)).toBeVisible();
  // One statement cell shows both amounts: what the statement printed and what the SMS says.
  const smsSays = evidence.source.smsSays.replace("{value}", "5,000.00 টাকা");
  await expect(page.getByRole("definition").filter({ hasText: smsSays })).toHaveText(/^500\.00\sটাকা/);
  await page.locator("main").getByRole("link", { name: shared.features.demo.title }).tap();
  await expect(page).toHaveURL(/\/demo$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(shared.features.demo.title);
  await done();
});

test("scored: reasons, a number down to its SMS, and a dragged loan amount", async ({ page }) => {
  const done = watch(page);
  await openCard(page, "scored");
  await expect(page.getByTestId("score")).toHaveText(/^\d{3}$/);
  await next(page);
  await step(page, "scored", "sources");
  await page.getByRole("button", { name: evidence.figures.external_inflow_total }).tap();
  await page.getByRole("button", { name: evidence.kind.RECEIPT }).first().tap();
  await expect(page.getByTestId("sms-text")).toContainText("SYNTHETIC: Receipt");
  await expect(page.getByText(evidence.source.allAgree)).toBeVisible();
  await page.getByRole("button", { name: evidence.close }).tap();
  await next(page);
  await step(page, "scored", "loan");
  await expect(page.getByText(evidence.loan.status.within).first()).toBeVisible();

  const thumb = (await page.locator("[data-slot=slider-thumb]").boundingBox())!;
  const track = (await page.locator("[data-slot=slider-track]").boundingBox())!;
  await page.mouse.move(thumb.x + thumb.width / 2, thumb.y + thumb.height / 2);
  await page.mouse.down();
  await page.mouse.move(track.x + track.width * 0.7, track.y, { steps: 10 });
  await page.mouse.up();
  await expect(page.getByText(evidence.loan.status.above).first()).toBeVisible();
  await done();
});

test("withheld: the one record, what is missing and what would fix it", async ({ page }) => {
  const done = watch(page);
  await openCard(page, "withheld");
  await step(page, "withheld", "record");
  await next(page);
  await expect(page.getByText(evidence.checks.what.bills_unknown)).toBeVisible();
  await next(page);
  await expect(page.getByText(evidence.checks.how.missing_days)).toBeVisible();
  await expect(page.getByText(demo.notLow)).toBeVisible();
  await done();
});

test("patterns: the tailoring shop", async ({ page }) => {
  const done = watch(page);
  await openCard(page, "patterns");
  await expect(page.getByRole("heading", { name: evidence.signals.rule.circular_transfers.title })).toBeVisible();
  await page.getByRole("button", { name: evidence.signals.rule.sudden_deposit.title }).tap();
  await expect(page.getByRole("heading", { name: evidence.signals.rule.sudden_deposit.title })).toBeVisible();
  await next(page);
  await expect(page.getByText(evidence.source.disagree)).toBeVisible();
  await next(page);
  await expect(page.getByText(evidence.checks.withheld)).toBeVisible();
  await done();
});

test("altered statement: the tea stall", async ({ page }) => {
  const done = watch(page);
  await openCard(page, "altered");
  await expect(page.getByText(evidence.source.rowBreaks)).toBeVisible();
  await next(page);
  await expect(page.getByText(evidence.source.disagree)).toBeVisible();
  await next(page);
  await expect(page.getByText(evidence.checks.withheld)).toBeVisible();
  await page.getByRole("link", { name: demo.allCards }).first().tap();
  await expect(page).toHaveURL(/\/demo$/);
  await done();
});

test("the real-records card holds no data and leads to a page that asks for the code", async ({ page }) => {
  await page.goto("/demo");
  await page.getByRole("link", { name: demo.cards.real.open }).tap();
  await expect(page).toHaveURL(/\/real-records$/);
  await expect(page.getByLabel(lending.access.label)).toBeVisible();
});
