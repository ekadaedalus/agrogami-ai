import { defineConfig } from "@playwright/test";

const port = 3100;

// Uses the installed Google Chrome, so no browser download. Build first: npm run build.
export default defineConfig({
  testDir: "e2e",
  outputDir: "test-results",
  use: { baseURL: `http://127.0.0.1:${port}`, channel: "chrome" },
  webServer: {
    command: `npm run start -- --hostname 127.0.0.1 --port ${port}`,
    url: `http://127.0.0.1:${port}`,
    reuseExistingServer: false,
  },
});
