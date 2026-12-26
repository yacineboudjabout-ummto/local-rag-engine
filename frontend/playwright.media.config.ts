import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

/* `make media`: records the pictures and animations of the README from the running application. It
 * uses the same servers as the browser tests: real search models, an empty temporary library and a
 * simulated language model. */
export default defineConfig(base, { testDir: "./media", timeout: 120_000, reporter: "list" });
