import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Toaster } from "sonner";

import { AppShell } from "@/components/layout/AppShell";
import InspectPage from "@/pages/InspectPage";
import HistoryPage from "@/pages/HistoryPage";
import AnalyticsPage from "@/pages/AnalyticsPage";
import ModelPage from "@/pages/ModelPage";
import ProductsPage from "@/pages/ProductsPage";
import { ProductProvider } from "@/products/ProductContext";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { refetchOnWindowFocus: false, staleTime: 10_000, retry: 1 },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ProductProvider>
        <AppShell>
          <Routes>
            <Route path="/" element={<Navigate to="/inspect" replace />} />
            <Route path="/inspect" element={<InspectPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="/products" element={<ProductsPage />} />
            <Route path="/model" element={<ModelPage />} />
          </Routes>
        </AppShell>
        </ProductProvider>
        <Toaster
          theme="dark"
          position="bottom-right"
          toastOptions={{
            style: {
              background: "var(--color-overlay)",
              border: "1px solid var(--color-line-strong)",
              color: "var(--color-ink)",
            },
          }}
        />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
