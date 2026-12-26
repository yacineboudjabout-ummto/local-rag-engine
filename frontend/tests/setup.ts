import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

// jsdom implements neither of these.
Element.prototype.scrollIntoView = vi.fn();
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
  this.dispatchEvent(new Event("close"));
};
globalThis.ResizeObserver = class {
  constructor(private callback: ResizeObserverCallback) {}
  observe(target: Element) {
    // jsdom has no layout. A size is needed before anything that measures itself is shown.
    this.callback([{ target, contentRect: { width: 600, height: 800 } } as unknown as ResizeObserverEntry], this);
  }
  unobserve() {}
  disconnect() {}
};
// The layout asks whether the page fits beside the answer.
globalThis.matchMedia = ((query: string) => ({
  matches: true, media: query, addEventListener() {}, removeEventListener() {},
})) as unknown as typeof matchMedia; // prettier-ignore
Element.prototype.scrollTo = vi.fn() as unknown as typeof Element.prototype.scrollTo;
