import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}

Object.defineProperty(globalThis, "ResizeObserver", {
  configurable: true,
  value: ResizeObserverMock,
});

// jsdom ships no pointer capture and no layout engine, so Radix Select, Popover and
// Dialog throw the moment a click reaches them. Individual suites used to patch this
// themselves; it belongs here so every new test gets the same environment.
Object.defineProperty(window.HTMLElement.prototype, "hasPointerCapture", {
  configurable: true,
  value: (): boolean => false,
});
for (const method of ["setPointerCapture", "releasePointerCapture", "scrollIntoView"] as const) {
  Object.defineProperty(window.HTMLElement.prototype, method, {
    configurable: true,
    value: (): void => undefined,
  });
}

Object.defineProperty(window, "matchMedia", {
  configurable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => undefined,
    removeListener: () => undefined,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    dispatchEvent: () => false,
  }),
});

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});