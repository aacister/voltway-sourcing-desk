/** The end-to-end tests' own addresses and settings, apart from those of npm run dev. */
const AUTH_PORT = 8199;
const APP_PORT = 8100;
const SIM_PORT = 8182;
const AGENTS_PORT = 8180;

export const AUTH = `http://127.0.0.1:${String(AUTH_PORT)}`;
export const APP = `http://127.0.0.1:${String(APP_PORT)}`;
export const SIM = `http://127.0.0.1:${String(SIM_PORT)}`;
export const AGENTS = `http://127.0.0.1:${String(AGENTS_PORT)}`;
export const PASSWORD = "end-to-end-password";

export const ENV = {
  DATABASE_URL: "sqlite:///e2e/test.db",
  DASHBOARD_DIST: "e2e/dist",
  USER_PASSWORD: PASSWORD,
  VITE_SUPABASE_URL: AUTH,
  VITE_SUPABASE_PUBLISHABLE_KEY: "end-to-end-key",
  SUPPLIER_SIM_URL: SIM,
  SOURCING_API: APP,
  BUYER_AGENTS_URL: AGENTS,
  SUPPLIER_WEBHOOK_SECRET: "end-to-end-secret",
  SOURCING_API_KEY: "end-to-end-agent-key",
  OPENROUTER_API_KEY: "open-router-key",
  SIM_MODE: "scripted",
};

export const START_AUTH = `uv run uvicorn e2e.supabase_auth:app --port ${String(AUTH_PORT)}`;
export const START_SIM = `uv run uvicorn supplier_sim.entrypoint:app --port ${String(SIM_PORT)}`;
export const START_AGENTS = `uv run uvicorn e2e.agents:app --port ${String(AGENTS_PORT)}`;
export const START_APP = [
  "npx vite build dashboard --outDir ../e2e/dist --logLevel warn",
  "uv run python -m e2e.seed",
  `uv run uvicorn e2e.backend:app --port ${String(APP_PORT)}`,
].join(" && ");
