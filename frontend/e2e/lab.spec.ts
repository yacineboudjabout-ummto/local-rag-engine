import { readdirSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const EXAMPLES = path.resolve("../examples/documents");

test.beforeAll(async ({ request }) => {
  // The tests can also run without ask.spec.ts, which fills the library.
  const api = "http://127.0.0.1:8100/api";
  if ((await (await request.get(`${api}/documents`)).json()).length === 0) {
    await request.post(`${api}/documents/examples`);
  }
  await expect
    .poll(async () => {
      const documents: { status: string }[] = await (await request.get(`${api}/documents`)).json();
      return documents.filter((document) => document.status === "ready").length;
    })
    .toBe(readdirSync(EXAMPLES).length);
});

test("tuning moves the lines, and a lost passage is explained", async ({ page }) => {
  await page.goto("/lab");
  await page.getByLabel("Question or search term").fill("How do we recover when a whole region fails?");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Why is this passage here?" })).toBeVisible();
  await page.getByLabel("Rerank candidates").fill("3");
  await expect(page.getByRole("status").filter({ hasText: "of the first" })).toBeVisible();

  await page.getByText("Find another passage").click();
  await page.getByLabel("Document", { exact: true }).selectOption({ label: "employee-handbook.md" });
  await page.getByLabel("Passage", { exact: true }).selectOption({ index: 2 });
  await expect(page.getByRole("heading", { name: "Why is this passage not here?" })).toBeVisible();
});

test("a marked sentence becomes a test question that can be evaluated", async ({ page }) => {
  await page.goto("/lab/questions");
  await page.getByLabel("Name of the new set").fill("from the browser");
  await page.getByLabel("Document", { exact: true }).selectOption({ label: "security-policy.pdf" });
  const passage = page.getByText("Passwords must have at least 14 characters.");
  await passage.waitFor();
  // Marked with the mouse, as a person would do it.
  await passage.evaluate((element) => {
    const text = element.firstChild as Text;
    const sentence = "Passwords must have at least 14 characters.";
    const start = text.data.indexOf(sentence);
    window.getSelection()?.setBaseAndExtent(text, start, text, start + sentence.length);
    element.dispatchEvent(new MouseEvent("mouseup", { bubbles: true }));
  });
  await page.getByLabel("Question", { exact: true }).fill("What is the shortest password allowed?");
  await page.getByRole("button", { name: "Save question" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();

  await page.goto("/lab/evaluation");
  await page.getByLabel("Set of questions").selectOption({ label: "from the browser, 1 question" });
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page.getByText("1 question about 1 document, split into")).toBeVisible({ timeout: 40_000 });
});
