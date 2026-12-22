import { AlertTriangle, Ban, Info } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Flag } from "@/types/api";

const STYLE = {
  blocking: { icon: Ban, cls: "border-ink-3/35 bg-ink-3/[0.07]", ic: "text-ink-2" },
  warning: { icon: AlertTriangle, cls: "border-warn/30 bg-warn/[0.07]", ic: "text-warn" },
  info: { icon: Info, cls: "border-line bg-raised/60", ic: "text-ink-3" },
} as const;

/** Explains why a result was not a plain PASS/FAIL. */
export function FlagList({ flags, className }: { flags: Flag[]; className?: string }) {
  if (flags.length === 0) return null;
  return (
    <ul className={cn("space-y-2", className)}>
      {flags.map((f) => {
        const s = STYLE[f.severity] ?? STYLE.info;
        const Icon = s.icon;
        return (
          <li
            key={f.code}
            className={cn("flex items-start gap-2.5 rounded-[8px] border px-3 py-2.5", s.cls)}
          >
            <Icon className={cn("mt-px size-3.5 shrink-0", s.ic)} strokeWidth={2.2} />
            <div className="min-w-0">
              <p className="font-mono text-micro tracking-wide text-ink-3">{f.code}</p>
              <p className="mt-1 text-caption leading-relaxed text-ink-2">{f.message}</p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
