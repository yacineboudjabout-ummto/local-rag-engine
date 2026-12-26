import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";

export const RAW = path.resolve("../.cache/media");
export const OUT = path.resolve("../docs/media");

/** A pointer that can be seen. The browser does not draw one in pictures. */
export async function showPointer(page: Page) {
  await page.evaluate(() => {
    const dot = document.createElement("div");
    dot.style.cssText =
      "position:fixed;z-index:9999;width:18px;height:18px;margin:-9px;border-radius:50%;pointer-events:none;background:#0007;border:2px solid #fff;left:-50px;top:-50px";
    document.body.append(dot);
    addEventListener("pointermove", (event) => {
      dot.style.left = `${event.clientX}px`;
      dot.style.top = `${event.clientY}px`;
    });
    addEventListener("pointerdown", () => (dot.style.background = "#000c"), true);
    addEventListener("pointerup", () => (dot.style.background = "#0007"), true);
  });
}

/** Keeps every picture the browser draws together with its time, so that the animation runs exactly
 * as fast as the application did. `scripts/make_gifs.py` puts them together. */
export async function record(page: Page, name: string, act: () => Promise<void>) {
  const folder = path.join(RAW, name);
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true });
  const session = await page.context().newCDPSession(page);
  const times: number[] = [];
  session.on("Page.screencastFrame", ({ data, metadata, sessionId }) => {
    writeFileSync(path.join(folder, `${String(times.length).padStart(5, "0")}.png`), Buffer.from(data, "base64"));
    times.push(metadata.timestamp ?? 0);
    void session.send("Page.screencastFrameAck", { sessionId });
  });
  await session.send("Page.startScreencast", { format: "png", everyNthFrame: 1 });
  await act();
  const end = Date.now() / 1000;
  await session.send("Page.stopScreencast");
  writeFileSync(path.join(folder, "times.json"), JSON.stringify([...times, end]));
}
