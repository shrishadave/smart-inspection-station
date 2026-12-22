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

  if (isLoading) {
    return <div className="h-11 w-28 animate-pulse rounded-[7px] bg-raised mouse:h-8 mouse:w-56" />;
  }

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        className="flex h-11 min-w-0 max-w-[46vw] items-center gap-2 rounded-[7px] border border-line bg-sunken px-2.5 transition-colors hover:border-line-strong sm:max-w-[32vw] mouse:h-8 mouse:max-w-none mouse:gap-2.5"
      >
        <Package className="size-3.5 shrink-0 text-ink-3" strokeWidth={2} />
        <span className="flex min-w-0 items-center gap-2">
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
          className="fixed inset-x-3 top-[62px] z-50 overflow-hidden rounded-[9px] border border-line-strong bg-overlay shadow-2xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-1.5 sm:w-[340px]"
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
                    "flex w-full items-start gap-2.5 rounded-[6px] px-2.5 py-2.5 text-left transition-colors min-h-[44px] mouse:min-h-0 sm:py-2",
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
