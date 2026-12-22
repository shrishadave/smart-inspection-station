import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ScoreGauge } from "./ScoreGauge";

describe("ScoreGauge", () => {
  it("shows the score and threshold to three decimals", () => {
    render(<ScoreGauge value={0.4271} threshold={0.55} fail={false} />);
    expect(screen.getByText("0.427")).toBeInTheDocument();
    expect(screen.getByText("THR 0.550")).toBeInTheDocument();
  });

  it("clamps out-of-range values", () => {
    render(<ScoreGauge value={1.9} threshold={-0.4} fail />);
    expect(screen.getByText("1.000")).toBeInTheDocument();
    expect(screen.getByText("THR 0.000")).toBeInTheDocument();
  });

  it("exposes an accessible label", () => {
    render(<ScoreGauge value={0.5} threshold={0.5} fail={false} />);
    expect(screen.getByRole("img")).toHaveAttribute(
      "aria-label",
      "Anomaly score 0.500, threshold 0.500",
    );
  });
});
