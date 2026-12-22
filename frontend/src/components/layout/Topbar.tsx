import { useQuery } from "@tanstack/react-query";
import { useLocation } from "react-router-dom";
import { AlertTriangle, Cpu, FlaskConical } from "lucide-react";

import { api } from "@/lib/api";
import { ProductSelector } from "@/products/ProductSelector";
import { cn } from "@/lib/utils";

const TITLES: Record<string, { title: string; sub: string }> = {
  "/products": { title: "Products", sub: "Inspection profiles and their models" },
  "/inspect": { title: "Inspection", sub: "Run a part through the detector" },
  "/history": { title: "History", sub: "Every inspection on this station" },
  "/analytics": { title: "Analytics", sub: "Yield, score distribution and throughput" },
  "/model": { title: "Model", sub: "Training, calibration and evaluation" },
};

/** Engine badge. Makes it impossible to mistake demo output for real inference. */
function EngineBadge() {
  const { data, isLoading } = useQuery({
    queryKey: ["engine"],
    queryFn: api.engine,
    refetchInterval: 15_000,
  });

  if (isLoading) {
    return <div className="h-7 w-36 animate-pulse rounded-full bg-raised" />;
  }

  if (!data?.ready) {
    return (
      <div
        className="flex items-center gap-2 rounded-full border border-warn/35 bg-warn/10 px-3 py-1.5"
        title={data?.error ?? "Engine unavailable"}
      >
        <AlertTriangle className="size-3.5 text-warn" strokeWidth={2.2} />
        <span className="font-mono text-mini font-semibold tracking-wide text-warn">
          ENGINE OFFLINE
        </span>
      </div>
    );
  }

  const isReal = data.mode === "patchcore";
  const Icon = isReal ? Cpu : FlaskConical;

  return (
    <div
      className={cn(
        "flex items-center gap-2 rounded-full border px-3 py-1.5",
        isReal ? "border-pass/30 bg-pass/10" : "border-warn/35 bg-warn/10",
      )}
      title={data.description ?? undefined}
    >
      <Icon className={cn("size-3.5", isReal ? "text-pass" : "text-warn")} strokeWidth={2.2} />
      <span
        className={cn(
          "font-mono text-mini font-semibold tracking-wide",
          isReal ? "text-pass" : "text-warn",
        )}
      >
        {isReal ? "PATCHCORE - LIVE AI" : "DEMO MODE - NOT REAL AI"}
      </span>
    </div>
  );
}

export function Topbar() {
  const { pathname } = useLocation();
  const meta = TITLES[pathname] ?? { title: "Inspection", sub: "" };

  return (
    <header className="sticky top-0 z-20 flex h-[57px] items-center justify-between gap-4 border-b border-line bg-void/85 px-8 backdrop-blur-md max-md:px-4">
      <div className="min-w-0">
        <h1 className="truncate text-heading font-semibold tracking-tight">{meta.title}</h1>
        <p className="truncate text-caption text-ink-3">{meta.sub}</p>
      </div>
      <div className="flex shrink-0 items-center gap-2.5">
        <ProductSelector />
        <EngineBadge />
      </div>
    </header>
  );
}
