import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

interface Props {
  label: string;
  value: string;
  sub?: string;
  icon?: LucideIcon;
  tone?: "default" | "pass" | "fail" | "warn" | "brand";
  loading?: boolean;
}

const TONE = {
  default: "text-ink",
  brand: "text-brand",
  pass: "text-pass",
  fail: "text-fail",
  warn: "text-warn",
} as const;

export function StatCard({ label, value, sub, icon: Icon, tone = "default", loading }: Props) {
  return (
    <div className="panel px-4 py-3.5">
      <div className="flex items-start justify-between gap-2">
        <span className="label-eyebrow">{label}</span>
        {Icon && <Icon className="size-3.5 shrink-0 text-ink-3" strokeWidth={2} />}
      </div>
      {loading ? (
        <div className="mt-2.5 h-7 w-20 animate-pulse rounded bg-raised" />
      ) : (
        <div
          className={cn(
            "mt-1.5 font-mono text-metric font-semibold leading-none tracking-tight",
            TONE[tone],
          )}
        >
          {value}
        </div>
      )}
      {sub && <div className="mt-1.5 text-caption text-ink-3">{sub}</div>}
    </div>
  );
}
