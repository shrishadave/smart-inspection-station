import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { VERDICT_META, VerdictBadge } from "./VerdictBadge";
import type { Verdict } from "@/types/api";

describe("VerdictBadge", () => {
  it("renders PASS with the pass tone", () => {
    render(<VerdictBadge verdict="PASS" />);
    const el = screen.getByText("PASS");
    expect(el).toBeInTheDocument();
    expect(el.className).toContain("text-pass");
  });

  it("renders FAIL with the fail tone", () => {
    render(<VerdictBadge verdict="FAIL" />);
    expect(screen.getByText("FAIL").className).toContain("text-fail");
  });

  it("renders REVIEW with the warning tone", () => {
    render(<VerdictBadge verdict="REVIEW" />);
    expect(screen.getByText("REVIEW").className).toContain("text-warn");
  });

  it("renders OUT_OF_SCOPE as a neutral state, never as a failure", () => {
    render(<VerdictBadge verdict="OUT_OF_SCOPE" />);
    const el = screen.getByText("OUT OF SCOPE");
    expect(el).toBeInTheDocument();
    // An unsupported image must not be coloured like a defective part.
    expect(el.className).not.toContain("text-fail");
  });

  it("defines all four outcomes with distinct labels", () => {
    const verdicts: Verdict[] = ["PASS", "FAIL", "REVIEW", "OUT_OF_SCOPE"];
    const labels = verdicts.map((v) => VERDICT_META[v].label);
    expect(new Set(labels).size).toBe(4);
    expect(VERDICT_META.OUT_OF_SCOPE.label).toMatch(/unsupported/i);
  });
});
