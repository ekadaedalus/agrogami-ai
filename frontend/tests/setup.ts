import "@testing-library/jest-dom/vitest";
import { vi } from "vitest";

// jsdom has no layout, so it cannot scroll. Tests check what was scrolled to. It returns a promise, as Chrome does.
if (typeof Element !== "undefined") Element.prototype.scrollIntoView = vi.fn(async () => {});
