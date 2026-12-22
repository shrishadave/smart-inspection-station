import {
  createContext, useCallback, useContext, useEffect, useMemo, useState,
  type ReactNode,
} from "react";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { ProductProfile } from "@/types/api";

const STORAGE_KEY = "sis.selectedProductId";

interface ProductState {
  profiles: ProductProfile[];
  selected: ProductProfile | null;
  selectedId: number | null;
  select: (id: number) => void;
  isLoading: boolean;
}

const Ctx = createContext<ProductState | null>(null);

function readStored(): number | null {
  const raw = window.localStorage.getItem(STORAGE_KEY);
  const n = raw == null ? NaN : Number(raw);
  return Number.isFinite(n) ? n : null;
}

export function ProductProvider({ children }: { children: ReactNode }) {
  const { data, isLoading } = useQuery({
    queryKey: ["profiles"],
    queryFn: () => api.profiles(),
    refetchInterval: 20_000,
  });
  const profiles = useMemo(() => data ?? [], [data]);
  const [selectedId, setSelectedId] = useState<number | null>(readStored);

  // Settle on a valid selection: the stored one if it still exists, otherwise the
  // first product that can actually be inspected, otherwise simply the first.
  useEffect(() => {
    if (profiles.length === 0) return;
    const stillValid = profiles.some((p) => p.id === selectedId);
    if (stillValid) return;
    const next = profiles.find((p) => p.inspectable) ?? profiles[0];
    setSelectedId(next.id);
  }, [profiles, selectedId]);

  useEffect(() => {
    if (selectedId != null) window.localStorage.setItem(STORAGE_KEY, String(selectedId));
  }, [selectedId]);

  const select = useCallback((id: number) => setSelectedId(id), []);
  const selected = profiles.find((p) => p.id === selectedId) ?? null;

  const value = useMemo<ProductState>(
    () => ({ profiles, selected, selectedId: selected?.id ?? null, select, isLoading }),
    [profiles, selected, select, isLoading],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useProduct(): ProductState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useProduct must be used inside <ProductProvider>");
  return ctx;
}
