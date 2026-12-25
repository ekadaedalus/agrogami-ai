import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { FEATURES } from "../src/lib/features";

const text = (locale: "bn" | "en") => JSON.parse(readFileSync(`messages/${locale}/shared.json`, "utf8"));
const [bn, en] = [text("bn"), text("en")];

for (const width of [360, 1280]) {
  test(`every page opens in Bangla without errors or sideways scrolling at ${width}px`, async ({ page }) => {
    test.setTimeout(120_000);
    const problems: string[] = [];
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
    await page.setViewportSize({ width, height: 800 });
    for (const { id, href } of FEATURES) {
      const response = await page.goto(href);
      expect(response?.status(), href).toBe(200);
      await expect(page.locator("html")).toHaveAttribute("lang", "bn");
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(id === "home" ? bn.tagline : bn.features[id].title);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(overflow, href).toBeLessThanOrEqual(0);
    }
    expect(problems).toEqual([]);
  });
}

test("the English choice changes the page and survives a reload", async ({ page }) => {
  await page.goto("/lender");
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(en.features.lender.title);
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page).toHaveTitle(new RegExp(en.features.lender.title));
  await page.getByRole("button", { name: "বাংলা" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(bn.features.lender.title);
});

test("the phone menu opens, goes to a page and closes", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto("/");
  await page.getByRole("button", { name: bn.menu, exact: true }).click();
  const menu = page.getByRole("dialog");
  await menu.getByRole("link", { name: bn.features.borrower.title }).click();
  await expect(page).toHaveURL(/\/borrower$/);
  await expect(menu).toBeHidden();
});

test("an unknown address says so in Bangla", async ({ page }) => {
  const response = await page.goto("/no-such-page");
  expect(response?.status()).toBe(404);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(bn.notFound);
});
