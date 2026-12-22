import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProductProvider } from "./ProductContext";
import { ProductSelector } from "./ProductSelector";
import type { ProductProfile } from "@/types/api";

function profile(over: Partial<ProductProfile>): ProductProfile {
  return {
    id: 1, slug: "p", name: "Product", description: "", source_kind: "mvtec",
    category: "bottle", dataset_path: "/d", dataset_present: true,
    backbone: "resnet18", layers: "layer2+layer3", image_size: 256,
    coreset_ratio: 0.01, min_defect_area: 120, is_builtin: true, archived: false,
    created_at: new Date().toISOString(), status: "ready", status_reason: "ok",
    inspectable: true, active_model_id: 3, model_count: 1,
    test_auroc: 1, test_f1: 1, trained_at: null,
    ...over,
  };
}

const PROFILES = [
  profile({ id: 1, slug: "mvtec-bottle", name: "MVTec AD - Bottle" }),
  profile({
    id: 2, slug: "mvtec-toothbrush", name: "MVTec AD - Toothbrush",
    status: "untrained", inspectable: false, active_model_id: null,
    model_count: 0, test_auroc: null, test_f1: null,
  }),
];

function renderSelector() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ProductProvider>
        <ProductSelector />
      </ProductProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(PROFILES), {
    status: 200, headers: { "Content-Type": "application/json" },
  })));
});
afterEach(() => vi.unstubAllGlobals());

describe("ProductSelector", () => {
  it("defaults to the first inspectable product", async () => {
    renderSelector();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /MVTec AD - Bottle/ })).toBeInTheDocument());
  });

  it("lists every product with its validation status", async () => {
    renderSelector();
    const trigger = await screen.findByRole("button", { name: /Bottle/ });
    await userEvent.click(trigger);

    expect(await screen.findByRole("listbox")).toBeInTheDocument();
    expect(screen.getByText("MVTec AD - Toothbrush")).toBeInTheDocument();
    // An untrained product is still listed, but visibly not validated.
    expect(screen.getByText("Not trained")).toBeInTheDocument();
  });

  it("switches product and remembers the choice", async () => {
    renderSelector();
    await userEvent.click(await screen.findByRole("button", { name: /Bottle/ }));
    await userEvent.click(screen.getByText("MVTec AD - Toothbrush"));

    await waitFor(() =>
      expect(screen.getByRole("button", { name: /Toothbrush/ })).toBeInTheDocument());
    expect(window.localStorage.getItem("sis.selectedProductId")).toBe("2");
  });
});
