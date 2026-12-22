import { AlertTriangle, Ban, Check, X } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Verdict } from "@/types/api";

/** Visual + semantic definition of each outcome. Order matters: this is the legend. */
export const VERDICT_META: Record<
  Verdict,
  { label: string; short: string; icon: typeof Check; tone: string; dot: string; blurb: string }
> = {
  PASS: {
    label: "Normal product",
    short: "PASS",
    icon: Check,
    tone: "border-pass/30 bg-pass/10 text-pass",
    dot: "bg-pass",
    blurb: "Within the normal range learned from good parts.",
  },
  FAIL: {
    label: "Defect detected",
    short: "FAIL",
    icon: X,
    tone: "border-fail/30 bg-fail/10 text-fail",
    dot: "bg-fail",
    blurb: "A localised anomaly above the calibrated threshold.",
  },
  REVIEW: {
    label: "Needs operator review",
    short: "REVIEW",
    icon: AlertTriangle,
    tone: "border-warn/35 bg-warn/10 text-warn",
    dot: "bg-warn",
    blurb: "Score sits where validation could not separate the classes.",
  },
  OUT_OF_SCOPE: {
    label: "Unsupported image",
    short: "OUT OF SCOPE",
    icon: Ban,
    tone: "border-ink-3/40 bg-ink-3/10 text-ink-2",
    dot: "bg-ink-3",
    blurb: "Not the product or imaging conditions this model is validated for.",
  },
};

export function VerdictBadge({
  verdict,
  size = "md",
}: {
  verdict: Verdict;
  size?: "sm" | "md" | "lg";
}) {
  const meta = VERDICT_META[verdict] ?? VERDICT_META.OUT_OF_SCOPE;
  const Icon = meta.icon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border font-mono font-semibold tracking-wide whitespace-nowrap",
        meta.tone,
        size === "sm" && "px-2 py-0.5 text-micro",
        size === "md" && "px-2.5 py-1 text-mini",
        size === "lg" && "px-3.5 py-1.5 text-title",
      )}
    >
      <Icon
        className={cn(size === "lg" ? "size-4" : size === "md" ? "size-3" : "size-2.5")}
        strokeWidth={3}
      />
      {meta.short}
    </span>
  );
}
