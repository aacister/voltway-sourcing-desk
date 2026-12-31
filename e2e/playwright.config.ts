import { defineConfig } from "@playwright/test";

import {
  AGENTS,
  APP,
  AUTH,
  ENV,
  SIM,
  START_AGENTS,
  START_APP,
  START_AUTH,
  START_SIM,
} from "./settings";

export default defineConfig({
  testDir: "tests",
  outputDir: "../test-results",
  fullyParallel: true,
  workers: 4,
  forbidOnly: true,
  use: { baseURL: APP, trace: "retain-on-failure" },
  webServer: [
    { command: START_AUTH, url: `${AUTH}/auth/v1/.well-known/jwks.json`, cwd: "..", env: ENV },
    { command: START_SIM, url: `${SIM}/ping`, cwd: "..", env: ENV },
    { command: START_AGENTS, url: `${AGENTS}/ping`, cwd: "..", env: ENV },
    { command: START_APP, url: APP, cwd: "..", env: ENV },
  ],
});
