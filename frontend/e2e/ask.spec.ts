import { readdirSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const EXAMPLES = path.resolve("../examples/documents");

const field = (page: Page) => page.getByRole("textbox", { name: "Question" }).last();
const ask = async (page: Page, question: string) => {
  await field(page).fill(question);
  await page.keyboard.press("Enter");
};
/** Text that lies under the marks, read from the invisible text layer of the page. */
const markedText = (page: Page) =>
  page.evaluate(() => {
    const marks = [...document.querySelectorAll("[data-mark]")].map((mark) => mark.getBoundingClientRect());
    return [...document.querySelectorAll(".textLayer span")]
      .filter((span) => {
        const box = span.getBoundingClientRect();
        const y = box.top + box.height / 2;
        return (
          box.width > 0 && marks.some((m) => y > m.top && y < m.bottom && box.left < m.right && box.right > m.left)
        );
      })
      .map((span) => span.textContent)
      .join(" ");
  });

test.describe.configure({ mode: "serial" });

test("add documents, ask, and see the cited passage on its page", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Set up in three steps" })).toBeVisible();
  await expect(page.getByText("Both are on this computer.")).toBeVisible();
  await page.getByRole("link", { name: "Add documents" }).click();
  const files = readdirSync(EXAMPLES).map((name) => path.join(EXAMPLES, name));
  await page.getByLabel("Files to add").setInputFiles(files);
  await expect(page.getByText(`${files.length} documents, 83 searchable chunks`)).toBeVisible({ timeout: 60_000 });

  await page.goto("/");
  await expect(field(page)).toBeFocused();
  await page.getByRole("button", { name: "Keep conversations" }).click();
  await ask(page, "How often are the master encryption keys rotated?");

  const citation = page.getByRole("button", { name: "Source 1: security-policy.pdf, page 2", exact: true });
  await expect(citation).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("page 2 of 3", { exact: true })).toBeVisible();
  await expect.poll(() => markedText(page)).toContain("Master keys are rotated every 90 days");
  // The line from the sentence to the page.
  await expect.poll(() => page.locator("[data-thread] path").getAttribute("d")).toMatch(/^M/);
  // Pointing at a source in another document marks nothing here, so the line stays where it is.
  const line = await page.locator("[data-thread] path").getAttribute("d");
  await page
    .getByRole("button", { name: /^Source 2: (?!security-policy)/ })
    .last()
    .hover();
  await page.waitForTimeout(300);
  expect(await page.locator("[data-thread] path").getAttribute("d")).toBe(line);
  await page.mouse.move(5, 5);

  // Turning the page takes the mark away, and there is a way back.
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.getByText("page 3 of 3", { exact: true })).toBeVisible();
  await expect(page.locator("[data-mark]")).toHaveCount(0);
  await page.getByRole("button", { name: "Back to the marked page" }).click();
  await expect(page.locator("[data-mark]").first()).toBeVisible();
});

test("the rank flow draws a stage only after it has finished", async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => {
    const log: string[] = [];
    Object.assign(window, { log });
    new MutationObserver(() => {
      const count = (color: string) => document.querySelectorAll(`.flow-path[stroke="var(--${color})"]`).length;
      const state = `${count("dense") > 0 ? "fused" : ""} ${count("rerank") > 0 ? "reranked" : ""}`.trim();
      if (state && log.at(-1) !== state) log.push(state);
    }).observe(document.body, { subtree: true, childList: true });
  });
  await ask(page, "What does the error GW-504 mean?");
  await expect(page.getByText("Written by")).toBeVisible();
  expect(await page.evaluate(() => (window as unknown as { log: string[] }).log)).toEqual(["fused", "fused reranked"]);
});

test("a Markdown source opens at the passage", async ({ page }) => {
  await page.goto("/");
  await ask(page, "What does the error GW-504 mean?");
  const sheet = page.locator("[data-text-page]");
  await expect(sheet).toContainText("GW-504");
  const marked = () =>
    page.evaluate(() =>
      [...(CSS.highlights.get("passage") ?? [])].map((range) => (range as Range).toString()).join(" "),
    );
  await expect.poll(marked).toContain("The upstream service did not start to answer in time.");
});

test("conversations survive a reload and can be removed", async ({ page }) => {
  await page.goto("/");
  await ask(page, "How long must a password be?");
  await expect(page.getByText("Written by")).toBeVisible();
  await expect(page).toHaveURL(/\?c=[0-9a-f]{32}$/);
  await page.reload();
  await expect(page.getByRole("heading", { name: "How long must a password be?" })).toBeVisible();

  const item = page.getByRole("listitem").filter({ hasText: "How long must a password be?" }).first();
  await item.hover();
  await item.getByRole("button", { name: /^Actions for/ }).click();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Ask your documents" })).toBeVisible();
  await expect(page.getByRole("link", { name: "How long must a password be?" })).toHaveCount(0);
});

test("a long answer stays in view until the reader scrolls up", async ({ page }) => {
  await page.setViewportSize({ width: 1100, height: 600 });
  await page.goto("/");
  await ask(page, "Give me a long description of what happens in a disaster");
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(40);
  await page.mouse.move(420, 300);
  await page.mouse.wheel(0, -2000);
  // One line that arrives in the same frame can be added to the reader's own scrolling.
  const LINE = 40;
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeLessThan(LINE);
  await expect(page.getByText("Written by")).toBeVisible();
  expect(await page.evaluate(() => window.scrollY)).toBeLessThan(LINE);
});

test("Arabic is laid out from right to left from the first paint", async ({ page, context }) => {
  await context.addCookies([{ name: "rag.locale", value: "ar", url: "http://127.0.0.1:3100" }]);
  const html = await (await page.request.get("/")).text();
  expect(html).toContain('lang="ar" dir="rtl"');
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "اسأل مستنداتك" })).toBeVisible();
});

test("addresses of version 1.0 still work", async ({ page }) => {
  for (const [old, now] of [
    ["/chat", "/"],
    ["/documents", "/library"],
    ["/playground", "/lab"],
    ["/evaluation", "/lab/evaluation"],
    ["/benchmarks", "/lab/benchmarks"],
  ] as const) {
    await page.goto(old);
    expect(new URL(page.url()).pathname).toBe(now);
  }
});
