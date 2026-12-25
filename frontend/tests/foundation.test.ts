import { existsSync, readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { DEFAULT_LOCALE, NAMESPACES, toLocale } from "@/i18n/config";
import { api, ApiError } from "@/lib/api";
import { FEATURES } from "@/lib/features";
import { formatTaka } from "@/lib/format";

function flatten(value: object, prefix = ""): Record<string, string> {
  return Object.fromEntries(
    Object.entries(value).flatMap(([key, item]) =>
      typeof item === "string" ? [[prefix + key, item]] : Object.entries(flatten(item, `${prefix}${key}.`)),
    ),
  );
}
const messages = (locale: string, name: string) =>
  flatten(JSON.parse(readFileSync(`messages/${locale}/${name}.json`, "utf8")));

describe("languages", () => {
  it("opens in Bangla unless English was chosen", () => {
    expect(DEFAULT_LOCALE).toBe("bn");
    expect(toLocale(undefined)).toBe("bn");
    expect(toLocale("fr")).toBe("bn");
    expect(toLocale("en")).toBe("en");
  });

  it.each(NAMESPACES)("%s has the same text keys and placeholders in both languages", (name) => {
    const [bn, en] = [messages("bn", name), messages("en", name)];
    expect(Object.keys(bn).sort()).toEqual(Object.keys(en).sort());
    const placeholders = (text: string) => (text.match(/\{\w+/g) ?? []).sort();
    for (const key of Object.keys(en)) {
      expect(bn[key].trim(), key).not.toBe("");
      expect(placeholders(bn[key]), key).toEqual(placeholders(en[key]));
    }
  });
});

describe("Bangla wording", () => {
  const files = [...NAMESPACES.map((name) => `messages/bn/${name}.json`), "src/components/trust/status.json"];

  it.each(files)("%s uses the agreed words and 0-9 digits", (file) => {
    const text = readFileSync(file, "utf8").normalize("NFC");
    const old = /[০-৯]|কাল্পনিক|সিন্থেটিক|সিনথেটিক|বানানো|ব্যালান্স|দৃষ্টান্তমূলক|প্রকল্প স্কোর|উদাহরণ স্কোর/g;
    expect(text.match(new RegExp(old.source.normalize("NFC"), "g")) ?? []).toEqual([]);
  });
});

describe("pages", () => {
  it("has one page file per menu entry, on a path FastAPI does not own", () => {
    expect(new Set(FEATURES.map((feature) => feature.href)).size).toBe(FEATURES.length);
    for (const { href } of FEATURES) {
      expect(existsSync(`src/app${href === "/" ? "" : href}/page.tsx`), href).toBe(true);
      expect(href).not.toMatch(/^\/(docs|api|health|ready)(\/|$)/);
    }
  });
});

describe("page flags", () => {
  // The page file and the page component it opens: enough to see an access gate or the empty page.
  const code = (href: string) => {
    const page = readFileSync(`src/app${href === "/" ? "" : href}/page.tsx`, "utf8");
    const parts = [...page.matchAll(/from "@\/(components\/(?!ui\/|feature-page)[^"]+)"/g)].map(([, path]) => `src/${path}.tsx`);
    return [page, ...parts.filter((path) => !path.endsWith("/access.tsx")).map((path) => readFileSync(path, "utf8"))].join("\n");
  };

  it.each(FEATURES)("$href really is $state", ({ href, state }) => {
    expect(code(href).includes("<EmptyFeature")).toBe(state === "notBuilt");
    expect(code(href).includes("<AccessGate>")).toBe(state === "code");
  });
});

describe("formatTaka", () => {
  it("shows the exact decimal with lakh grouping", () => {
    expect(formatTaka("1234567.50", "en")).toBe("Tk 12,34,567.50");
    expect(formatTaka("1234567.50", "bn")).toBe("12,34,567.50 টাকা");
    expect(formatTaka("9007199254740993.01", "en")).toBe("Tk 9,00,71,99,25,47,40,993.01");
  });
});

describe("api", () => {
  it("returns checked data, and errors without the response body", async () => {
    const fetchMock = vi.fn<typeof fetch>();
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockResolvedValueOnce(Response.json({ ok: true }));
    await expect(api("/api/v1/x", z.object({ ok: z.boolean() }), { token: "synthetic" })).resolves.toEqual({ ok: true });
    expect(fetchMock.mock.calls[0][1]?.headers).toEqual({ "X-Agrogami-Token": "synthetic" });

    fetchMock.mockResolvedValueOnce(Response.json({ detail: "private detail" }, { status: 403 }));
    const error = (await api("/api/v1/x", z.unknown()).catch((reason) => reason)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(403);
    expect(error.message).not.toContain("private detail");

    fetchMock.mockResolvedValueOnce(Response.json({ ok: "wrong" }));
    await expect(api("/api/v1/x", z.object({ ok: z.boolean() }))).rejects.toThrow();
    vi.unstubAllGlobals();
  });
});
