import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";

import { cn } from "@/lib/utils";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell({ children }: { children: ReactNode }) {
  const [navOpen, setNavOpen] = useState(false);
  const { pathname } = useLocation();

  const close = useCallback(() => setNavOpen(false), []);

  // A drawer that survives navigation would cover the page the operator just
  // chose, so it closes whenever the route changes.
  useEffect(() => { close(); }, [pathname, close]);

  useEffect(() => {
    if (!navOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    // Stop the page behind the drawer scrolling under the operator's finger.
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [navOpen, close]);

  return (
    <div className="min-h-screen bg-void text-ink">
      <Sidebar open={navOpen} onNavigate={close} />

      {/* Scrim: only ever present on small screens, where the nav is a drawer. */}
      <div
        aria-hidden={!navOpen}
        onClick={close}
        className={cn(
          "fixed inset-0 z-30 bg-void/70 backdrop-blur-sm transition-opacity lg:hidden",
          navOpen ? "opacity-100" : "pointer-events-none opacity-0",
        )}
      />

      <div className="lg:pl-[232px]">
        <Topbar onMenu={() => setNavOpen((v) => !v)} navOpen={navOpen} />
        <main className="mx-auto w-full max-w-[1600px] px-4 py-5 sm:px-6 lg:px-8 lg:py-7">
          {children}
        </main>
      </div>
    </div>
  );
}
