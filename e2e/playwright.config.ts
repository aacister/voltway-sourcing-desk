import { defineConfig } from "@playwright/test";

import { APP, AUTH, ENV, START_APP, START_AUTH } from "./settings";

export default defineConfig({
  testDir: "tests",
  outputDir: "../test-results",
  fullyParallel: true,
  workers: 4,
  forbidOnly: true,
  use: { baseURL: APP, trace: "retain-on-failure" },
  webServer: [
    { command: START_AUTH, url: `${AUTH}/auth/v1/.well-known/jwks.json`, cwd: "..", env: ENV },
    { command: START_APP, url: APP, cwd: "..", env: ENV },
  ],
});
