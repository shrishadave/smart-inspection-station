import { describe, expect, it } from "vitest";
import { cn } from "./utils";

describe("cn", () => {
  it("keeps a text colour alongside a custom font size", () => {
    // Regression: tailwind-merge used to treat `text-mini` as a colour and drop `text-pass`.
    const out = cn("text-pass", "text-mini");
    expect(out).toContain("text-pass");
    expect(out).toContain("text-mini");
  });

  it("still dedupes genuinely conflicting font sizes", () => {
    expect(cn("text-body", "text-title")).toBe("text-title");
  });

  it("still dedupes genuinely conflicting colours", () => {
    expect(cn("text-pass", "text-fail")).toBe("text-fail");
  });

  it("merges conditional classes", () => {
    expect(cn("p-2", false && "p-4", "m-1")).toBe("p-2 m-1");
  });
});
