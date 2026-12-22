import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FlagList } from "./FlagList";

describe("FlagList", () => {
  it("renders nothing when there are no flags", () => {
    const { container } = render(<FlagList flags={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows the code and the explanation for each flag", () => {
    render(
      <FlagList
        flags={[
          {
            code: "anomaly_covers_frame",
            message: "99.7% of the frame reads as anomalous.",
            severity: "blocking",
          },
          {
            code: "aspect_ratio_cropped",
            message: "Centre crop kept 66% of the image.",
            severity: "warning",
          },
        ]}
      />,
    );
    expect(screen.getByText("anomaly_covers_frame")).toBeInTheDocument();
    expect(screen.getByText(/99.7% of the frame/)).toBeInTheDocument();
    expect(screen.getByText("aspect_ratio_cropped")).toBeInTheDocument();
  });
});
