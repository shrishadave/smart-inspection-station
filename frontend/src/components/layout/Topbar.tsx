import { useQuery } from "@tanstack/react-query";
import { useLocation } from "react-router-dom";
import { AlertTriangle, Cpu, FlaskConical, Menu, X } from "lucide-react";

import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { ProductSelector } from "@/products/ProductSelector";

const TITLES: Record<string, { title: string; sub: string }> = {
  "/inspect": { title: "Inspection", sub: "Run a part through the detector" },
  "/history": { title: "History", sub: "Every inspection on this station" },
  "/analytics": { title: "Analytics", sub: "Yield, score distribution and throughput" },
  "/products": { title: "Products", sub: "Inspection profiles and their models" },
  "/model": { title: "Model", sub: "Training, calibration and evaluation" },
};

/**
 * Engine badge. Makes it impossible to mistake demo output for real inference.
 * The wording collapses to an icon on narrow screens, where the full label and
 * the product selector cannot both fit beside the page title.
 */
function EngineBadge() {
  const { data, isLoading } = useQuery({
    queryKey: ["engine"],
    queryFn: api.engine,
    refetchInterval: 15_000,
  });

  if (isLoading) {
    return <div className="h-7 w-9 animate-pulse rounded-full bg-raised sm:w-36" />;
  }

  const ready = Boolean(data?.ready);
  const isReal = ready && data?.mode === "patchcore";
  const Icon = !ready ? AlertTriangle : isReal ? Cpu : FlaskConical;
  const tone = !ready || !isReal ? "warn" : "pass";
  const label = !ready
    ? "ENGINE OFFLINE"
    : isReal
      ? "PATCHCORE - LIVE AI"
      : "DEMO MODE - NOT REAL AI";

  return (
    <div
      title={(!ready ? data?.error : data?.description) ?? label}
      aria-label={label}
      className={cn(
        "flex shrink-0 items-center gap-2 rounded-full border px-2.5 py-1.5 sm:px-3",
        tone === "pass" ? "border-pass/30 bg-pass/10" : "border-warn/35 bg-warn/10",
      )}
    >
      <Icon
        className={cn("size-3.5 shrink-0", tone === "pass" ? "text-pass" : "text-warn")}
        strokeWidth={2.2}
      />
      <span
        className={cn(
          "hidden font-mono text-mini font-semibold tracking-wide sm:inline",
          tone === "pass" ? "text-pass" : "text-warn",
        )}
      >
        {label}
      </span>
    </div>
  );
}

export function Topbar({
  onMenu,
  navOpen = false,
}: {
  onMenu?: () => void;
  navOpen?: boolean;
}) {
  const { pathname } = useLocation();
  const meta = TITLES[pathname] ?? { title: "Inspection", sub: "" };

  return (
    <header className="sticky top-0 z-20 flex h-[57px] items-center gap-2 border-b border-line bg-void/85 px-3 backdrop-blur-md sm:gap-3 sm:px-6 lg:px-8">
      <button
        type="button"
        onClick={onMenu}
        aria-label={navOpen ? "Close navigation" : "Open navigation"}
        aria-expanded={navOpen}
        aria-controls="station-nav"
        className="-ml-1 grid size-11 shrink-0 place-items-center rounded-[8px] text-ink-2 transition-colors hover:bg-raised hover:text-ink lg:hidden"
      >
        {navOpen ? <X className="size-5" strokeWidth={2} />
                 : <Menu className="size-5" strokeWidth={2} />}
      </button>

      <div className="min-w-0 flex-1">
        <h1 className="truncate text-heading font-semibold tracking-tight">
          {meta.title}
        </h1>
        {/* The subtitle is the first thing to go: the product selector matters more. */}
        <p className="hidden truncate text-caption text-ink-3 sm:block">{meta.sub}</p>
      </div>

      <div className="flex min-w-0 shrink items-center gap-2 sm:gap-2.5">
        <ProductSelector />
        <EngineBadge />
      </div>
    </header>
  );
}
