import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";

process.env.ARTHA_E2E_PASSWORD ??= randomUUID();

export default defineConfig({
  testDir: "./e2e",
  timeout: 60000,
  expect: { timeout: 15000 },
  use: { channel: process.env.ARTHA_BROWSER_CHANNEL || undefined },
  webServer: [
    {
      command: "python -m scripts.offline",
      cwd: "../backend",
      url: "http://127.0.0.1:8017/api/health",
      timeout: 120000,
    },
    {
      command: "npx --no-install vite --host 127.0.0.1 --port 5173 --strictPort",
      env: { VITE_API_PROXY_TARGET: "http://127.0.0.1:8017", VITE_API_BASE_URL: "/api" },
      url: "http://127.0.0.1:5173",
    },
  ],
});
