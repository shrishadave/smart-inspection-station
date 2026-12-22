import { describe, expect, it } from "vitest";
import { bytes, compactNum, ms, pct, score } from "./format";

describe("formatters", () => {
  it("formats percentages", () => {
    expect(pct(0.9231)).toBe("92.3%");
    expect(pct(1)).toBe("100.0%");
    expect(pct(0.5, 0)).toBe("50%");
  });

  it("formats latency with unit switching", () => {
    expect(ms(42)).toBe("42 ms");
    expect(ms(1500)).toBe("1.50 s");
  });

  it("formats scores to three decimals", () => {
    expect(score(0.1)).toBe("0.100");
  });

  it("formats bytes", () => {
    expect(bytes(900)).toBe("900 B");
    expect(bytes(2048)).toBe("2.0 KB");
    expect(bytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });

  it("formats compact numbers", () => {
    expect(compactNum(1500)).toBe("1.5K");
  });
});
