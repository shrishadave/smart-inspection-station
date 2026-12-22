import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, Package } from "lucide-react";

import { cn } from "@/lib/utils";
import { useProduct } from "./ProductContext";
import { StatusDot, StatusPill } from "./StatusPill";

/** The operator's product selection: which part is on the station right now. */
export function ProductSelector() {
  const { profiles, selected, select, isLoading } = useProduct();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (isLoading) return <div className="h-8 w-56 animate-pulse rounded-[7px] bg-raised" />;

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        className="flex h-8 items-center gap-2.5 rounded-[7px] border border-line bg-sunken px-2.5 transition-colors hover:border-line-strong"
      >
        <Package className="size-3.5 shrink-0 text-ink-3" strokeWidth={2} />
        <span className="flex items-center gap-2 min-w-0">
          {selected && <StatusDot status={selected.status} />}
          <span className="truncate text-body font-medium text-ink">
            {selected?.name ?? "Select product"}
          </span>
        </span>
        <ChevronDown
          className={cn("size-3.5 shrink-0 text-ink-3 transition-transform",
            open && "rotate-180")}
          strokeWidth={2}
        />
      </button>

      {open && (
        <div
          role="listbox"
          className="absolute right-0 z-40 mt-1.5 w-[340px] overflow-hidden rounded-[9px] border border-line-strong bg-overlay shadow-2xl"
        >
          <div className="label-eyebrow border-b border-line px-3 py-2">
            Product profile
          </div>
          <ul className="max-h-[340px] overflow-y-auto p-1">
            {profiles.map((p) => (
              <li key={p.id}>
                <button
                  role="option"
                  aria-selected={p.id === selected?.id}
                  onClick={() => { select(p.id); setOpen(false); }}
                  className={cn(
                    "flex w-full items-start gap-2.5 rounded-[6px] px-2.5 py-2 text-left transition-colors",
                    p.id === selected?.id ? "bg-raised" : "hover:bg-raised/60",
                  )}
                >
                  <Check
                    className={cn("mt-0.5 size-3.5 shrink-0",
                      p.id === selected?.id ? "text-brand" : "text-transparent")}
                    strokeWidth={3}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center justify-between gap-2">
                      <span className="truncate text-body font-medium text-ink">
                        {p.name}
                      </span>
                      <StatusPill status={p.status} size="sm" />
                    </span>
                    <span className="mt-1 block font-mono text-micro text-ink-3">
                      {p.backbone} · {p.category}
                      {p.test_auroc != null && ` · AUROC ${p.test_auroc.toFixed(3)}`}
                    </span>
                  </span>
                </button>
              </li>
            ))}
            {profiles.length === 0 && (
              <li className="px-3 py-4 text-caption text-ink-3">
                No product profiles configured.
              </li>
            )}
          </ul>
        </div>
      )}
    </div>
  );
}
