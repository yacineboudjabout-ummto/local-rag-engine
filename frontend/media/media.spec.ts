import { mkdirSync } from "node:fs";
import path from "node:path";
import { expect, test, type Locator, type Page } from "@playwright/test";
import { OUT, record, showPointer } from "./record";

const API = "http://127.0.0.1:8100/api";
const SIZE = { width: 1120, height: 700 };
const QUESTION = "Who can declare a disaster, and how quickly?";

test.describe.configure({ mode: "serial" });
test.use({ viewport: SIZE, deviceScaleFactor: 1 });

test.beforeAll(async ({ request }) => {
  mkdirSync(OUT, { recursive: true });
  await request.post(`${API}/documents/examples`);
  await expect
    .poll(
      async () => {
        const documents: { status: string }[] = await (await request.get(`${API}/documents`)).json();
        return documents.filter((document) => document.status === "ready").length;
      },
      { timeout: 90_000 },
    )
    .toBe(14);
  await request.put(`${API}/settings`, { data: { privacy: { store_conversations: false } } });
});

const pause = (page: Page, ms: number) => page.waitForTimeout(ms);
async function point(page: Page, target: Locator) {
  await target.scrollIntoViewIfNeeded();
  const box = await target.boundingBox();
  if (!box) throw new Error("Nothing to point at");
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 14 });
}
async function press(page: Page, target: Locator) {
  await point(page, target);
  await pause(page, 200);
  await page.mouse.down();
  await pause(page, 80);
  await page.mouse.up();
}
const question = (page: Page) => page.getByRole("textbox", { name: "Question" }).last();
const citation = (page: Page, number: number) =>
  page.getByRole("button", { name: new RegExp(`^Source ${number}: `) }).first();

test("ask", async ({ page }) => {
  await page.goto("/");
  await expect(question(page)).toBeFocused();
  await showPointer(page);
  await record(page, "ask", async () => {
    await pause(page, 500);
    await page.keyboard.type(QUESTION, { delay: 28 });
    await pause(page, 250);
    await page.keyboard.press("Enter");
    await expect(page.locator("[data-mark]").first()).toBeVisible();
    await pause(page, 2200);
    await press(page, citation(page, 2));
    await page.mouse.move(420, 690, { steps: 10 }); // so the preview does not cover the page
    await pause(page, 2300);
  });
});

test("lab", async ({ page }) => {
  await page.setViewportSize({ width: 1120, height: 900 });
  await page.goto("/lab");
  const field = page.getByLabel("Question or search term");
  await expect(field).toBeVisible();
  await showPointer(page);
  await field.click();
  await record(page, "lab", async () => {
    await page.keyboard.type("How much time off do new mothers get?", { delay: 28 });
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Why is this passage here?" })).toBeVisible();
    await pause(page, 1600);
    const weight = page.getByLabel("BM25 weight").first();
    // Figure and controls together, as far as the window allows.
    await page.evaluate(() => scrollTo({ top: 190, behavior: "smooth" }));
    await pause(page, 700);
    await point(page, weight);
    await weight.focus();
    for (let step = 0; step < 20; step++) {
      await page.keyboard.press("ArrowRight");
      await pause(page, 110);
    }
    await pause(page, 1600);
  });
});

test("library", async ({ page }) => {
  await page.goto("/library");
  await showPointer(page);
  await expect(page.getByRole("link", { name: "disaster-recovery.pdf" })).toBeVisible();
  await record(page, "library", async () => {
    await pause(page, 500);
    await press(page, page.getByRole("link", { name: "disaster-recovery.pdf" }));
    await expect(page.getByText("page 1 of 3", { exact: true })).toBeVisible();
    await showPointer(page);
    await pause(page, 1500);
    const size = page.getByRole("slider", { name: "Chunk size, in tokens" });
    await point(page, size);
    await size.focus();
    for (let step = 0; step < 14; step++) {
      await page.keyboard.press("ArrowLeft");
      await pause(page, 90);
    }
    await expect(page.getByText(/^Preview: /)).toBeVisible();
    await pause(page, 2200);
  });
});

for (const theme of ["light", "dark"] as const) {
  test(`pictures, ${theme}`, async ({ page, context }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.emulateMedia({ colorScheme: theme });
    const shoot = async (name: string) => {
      await pause(page, 500);
      await page.screenshot({ path: path.join(OUT, `${name}-${theme}.png`) });
    };
    await page.goto("/");
    await question(page).fill(QUESTION);
    await page.keyboard.press("Enter");
    await expect(page.locator("[data-mark]").first()).toBeVisible();
    await expect(page.getByRole("button", { name: /Copy/ }).first()).toBeVisible();
    await shoot("ask");

    await page.goto("/lab");
    await page.getByLabel("Question or search term").fill("How do we recover when a whole region fails?");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Why is this passage here?" })).toBeVisible();
    await shoot("lab");

    await page.goto("/library");
    await page.getByRole("link", { name: "disaster-recovery.pdf" }).click();
    await expect(page.getByText("page 1 of 3", { exact: true })).toBeVisible();
    await shoot("document");

    await context.addCookies([{ name: "rag.locale", value: "ar", url: page.url() }]);
    await page.goto("/library");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await shoot("arabic");
  });
}
