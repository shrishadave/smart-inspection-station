import { AlertTriangle, Ban, CheckCircle2, CircleDashed, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ProfileStatus } from "@/types/api";

export const STATUS_META: Record<
  ProfileStatus,
  { label: string; tone: string; dot: string; icon: typeof CheckCircle2 }
> = {
  ready: {
    label: "Validated",
    tone: "border-pass/30 bg-pass/10 text-pass",
    dot: "bg-pass",
    icon: CheckCircle2,
  },
  ready_limited: {
    label: "Limited validation",
    tone: "border-warn/35 bg-warn/10 text-warn",
    dot: "bg-warn",
    icon: AlertTriangle,
  },
  training: {
    label: "Training",
    tone: "border-brand-dim bg-brand/10 text-brand",
    dot: "bg-brand",
    icon: Loader2,
  },
  untrained: {
    label: "Not trained",
    tone: "border-ink-3/35 bg-ink-3/10 text-ink-2",
    dot: "bg-ink-3",
    icon: CircleDashed,
  },
  dataset_missing: {
    label: "No dataset",
    tone: "border-fail/30 bg-fail/10 text-fail",
    dot: "bg-fail",
    icon: Ban,
  },
  artifact_missing: {
    label: "Model missing",
    tone: "border-fail/30 bg-fail/10 text-fail",
    dot: "bg-fail",
    icon: Ban,
  },
};

export function StatusPill({
  status,
  size = "md",
}: {
  status: ProfileStatus;
  size?: "sm" | "md";
}) {
  const meta = STATUS_META[status] ?? STATUS_META.untrained;
  const Icon = meta.icon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border font-mono font-semibold tracking-wide whitespace-nowrap",
        meta.tone,
        size === "sm" ? "px-2 py-0.5 text-micro" : "px-2.5 py-1 text-mini",
      )}
    >
      <Icon
        className={cn("size-3", status === "training" && "animate-spin")}
        strokeWidth={2.6}
      />
      {meta.label}
    </span>
  );
}

export function StatusDot({ status }: { status: ProfileStatus }) {
  const meta = STATUS_META[status] ?? STATUS_META.untrained;
  return <span className={cn("size-1.5 shrink-0 rounded-full", meta.dot)} />;
}
