import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["**/dist/", "**/coverage/", ".venv/", "test-results/", "playwright-report/"] },
  js.configs.recommended,
  {
    files: ["{dashboard,e2e}/**/*.{ts,tsx}"],
    extends: [tseslint.configs.strictTypeChecked],
    languageOptions: { parserOptions: { projectService: true } },
  },
  { files: ["dashboard/**/*.{ts,tsx}"], extends: [reactHooks.configs.flat.recommended] },
);
