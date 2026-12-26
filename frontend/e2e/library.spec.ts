import { expect, test } from "@playwright/test";

test.describe.configure({ mode: "serial" });

test("a document is found by keyboard and shows its chunks on the page", async ({ page }) => {
  await page.goto("/");
  const field = page.getByRole("combobox", { name: "Search documents, conversations and actions" });
  // On a busy computer the page is visible before it listens to keys.
  await expect(async () => {
    await page.keyboard.press("Escape");
    await page.keyboard.press("Control+k");
    await expect(field).toBeFocused({ timeout: 1000 });
  }).toPass();
  await page.keyboard.type("security-pol");
  await expect(page.getByRole("option", { name: /security-policy\.pdf/ })).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/library\/.+/);
  await expect(page.getByText("page 1 of 3", { exact: true })).toBeVisible();

  // Another size is drawn before anything is changed.
  await page.getByRole("slider", { name: "Chunk size, in tokens" }).fill("80");
  await expect(page.getByText(/^Preview: \d+ chunks instead of 7\. Nothing has been changed yet\.$/)).toBeVisible();
  await page.reload();
  await expect(page.getByRole("slider", { name: "Chunk size, in tokens" })).toHaveValue("220");
});

test("a passage of a web page is marked in its text", async ({ page }) => {
  await page.goto("/library");
  const html = "<h1>Pumps</h1><p>Before.</p><p>Set the *blue* valve to 4&nbsp;bar &amp; wait.</p>";
  await page
    .getByLabel("Files to add")
    .setInputFiles({ name: "pumps.html", mimeType: "text/html", buffer: Buffer.from(html) });
  await page.getByRole("link", { name: "pumps.html" }).click();
  await expect(page.getByText("This is the text of the file without its layout.")).toBeVisible();
  await page.getByRole("button", { name: /blue/ }).click();
  const marked = () => [...(CSS.highlights.get("zone-on") ?? [])].map((range) => (range as Range).toString());
  await expect.poll(() => page.evaluate(marked)).toContain("Set the *blue* valve to 4 bar & wait.");
});

test("a deletion can be taken back", async ({ page }) => {
  await page.goto("/library");
  const link = page.getByRole("link", { name: "observability.md", exact: true });
  await page.getByLabel("Select observability.md").check();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await expect(link).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(link).toBeVisible();
  await page.reload();
  await expect(link).toBeVisible();
});

test("a preset says what it changes and is kept", async ({ page }) => {
  await page.goto("/settings");
  const fast = page.getByRole("radio", { name: /^Fast.*Hybrid \+ reranking › Hybrid/ });
  await fast.check();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("radio", { name: /^Fast/ })).toBeChecked();
  await page.getByRole("radio", { name: /^Balanced/ }).check();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
});
