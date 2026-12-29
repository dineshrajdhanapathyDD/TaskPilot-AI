import { beforeEach, describe, expect, it } from "vitest";
import { getDemoSessionId } from "./demoSession";

describe("demo session", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("creates and persists a UUID v4 on first visit", () => {
    const first = getDemoSessionId();
    expect(first).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    );
    expect(localStorage.getItem("taskpilot.demoSession")).toBe(first);
  });

  it("returns the persisted ID across reloads", () => {
    const first = getDemoSessionId();
    expect(getDemoSessionId()).toBe(first);
  });
});
