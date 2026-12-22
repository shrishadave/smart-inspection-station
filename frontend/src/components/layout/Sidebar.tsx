import { NavLink } from "react-router-dom";
import { Activity, BarChart3, Boxes, Package, ScanLine } from "lucide-react";
import { cn } from "@/lib/utils";

const NAV = [
  { to: "/inspect", label: "Inspect", icon: ScanLine, hint: "Run a part" },
  { to: "/history", label: "History", icon: Activity, hint: "Past results" },
  { to: "/analytics", label: "Analytics", icon: BarChart3, hint: "Yield + trends" },
  { to: "/products", label: "Products", icon: Package, hint: "Profiles" },
  { to: "/model", label: "Model", icon: Boxes, hint: "Train + calibrate" },
];

/**
 * Permanent rail from `lg` up; a slide-in drawer below it. The same markup serves
 * both so navigation never diverges between layouts.
 */
export function Sidebar({
  open = false,
  onNavigate,
}: {
  open?: boolean;
  onNavigate?: () => void;
}) {
  return (
    <aside
      id="station-nav"
      aria-label="Primary"
      aria-hidden={!open ? undefined : false}
      className={cn(
        "fixed inset-y-0 left-0 z-40 flex w-[280px] max-w-[85vw] flex-col border-r border-line bg-sunken",
        "transition-transform duration-200 ease-out will-change-transform",
        "lg:w-[232px] lg:translate-x-0",
        open ? "translate-x-0 shadow-2xl" : "-translate-x-full",
      )}
    >
      {/* Brand */}
      <div className="flex h-[57px] shrink-0 items-center gap-2.5 border-b border-line px-5">
        <div className="grid size-7 place-items-center rounded-[5px] border border-brand-dim bg-brand/10">
          <ScanLine className="size-[15px] text-brand" strokeWidth={2.2} />
        </div>
        <div className="leading-none">
          <div className="text-title font-semibold tracking-tight">Inspection</div>
          <div className="mt-[3px] font-mono text-micro tracking-[0.13em] text-ink-3">
            STATION 01
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 space-y-0.5 overflow-y-auto p-3">
        <div className="label-eyebrow px-2 pb-2 pt-1">Workspace</div>
        {NAV.map(({ to, label, icon: Icon, hint }) => (
          <NavLink
            key={to}
            to={to}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                // 44px tall on touch, tighter on the desktop rail.
                "group flex min-h-[44px] items-center gap-3 rounded-[7px] px-2.5 text-body transition-colors mouse:min-h-[36px]",
                isActive ? "bg-raised text-ink" : "text-ink-2 hover:bg-raised/60 hover:text-ink",
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={cn("size-4 shrink-0", isActive ? "text-brand" : "text-ink-3")}
                  strokeWidth={2}
                />
                <span className="flex-1 font-medium">{label}</span>
                <span className="text-micro text-ink-3 opacity-0 transition-opacity group-hover:opacity-100 max-lg:hidden">
                  {hint}
                </span>
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="shrink-0 border-t border-line px-5 py-3.5">
        <p className="font-mono text-micro leading-relaxed tracking-wide text-ink-3">
          PATCHCORE / RESNET18
          <br />
          PER-PRODUCT MODELS
        </p>
      </div>
    </aside>
  );
}
