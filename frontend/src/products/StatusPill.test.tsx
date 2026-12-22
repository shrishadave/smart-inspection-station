import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { STATUS_META, StatusPill } from "./StatusPill";
import type { ProfileStatus } from "@/types/api";

const ALL: ProfileStatus[] = [
  "ready", "ready_limited", "training",
  "untrained", "dataset_missing", "artifact_missing",
];

describe("StatusPill", () => {
  it("renders a validated product in the pass tone", () => {
    render(<StatusPill status="ready" />);
    expect(screen.getByText("Validated").className).toContain("text-pass");
  });

  it("warns rather than reassures for limited validation", () => {
    render(<StatusPill status="ready_limited" />);
    const el = screen.getByText("Limited validation");
    expect(el.className).toContain("text-warn");
    expect(el.className).not.toContain("text-pass");
  });

  it("marks a missing model as a failure state", () => {
    render(<StatusPill status="artifact_missing" />);
    expect(screen.getByText("Model missing").className).toContain("text-fail");
  });

  it("covers every status the API can return", () => {
    for (const s of ALL) expect(STATUS_META[s]).toBeDefined();
    // Every status reads differently: "no dataset" and "model missing" are
    // different problems and must not look like the same one to an operator.
    expect(new Set(ALL.map((s) => STATUS_META[s].label)).size).toBe(ALL.length);
  });
});
