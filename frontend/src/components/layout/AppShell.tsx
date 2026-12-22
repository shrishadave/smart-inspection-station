import type { ReactNode } from "react";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-void text-ink">
      <Sidebar />
      <div className="pl-[232px] max-lg:pl-0">
        <Topbar />
        <main className="mx-auto w-full max-w-[1600px] px-8 py-7 max-md:px-4">
          {children}
        </main>
      </div>
    </div>
  );
}
