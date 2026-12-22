import { useState } from "react";
import { ChevronDown, Info } from "lucide-react";

import { cn } from "@/lib/utils";
import { pct } from "@/lib/format";
import type { PolicyMetrics } from "@/types/api";

function Cell({
  label,
  value,
  sub,
  tone = "default",
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "default" | "pass" | "warn" | "muted";
}) {
  return (
    <div className="bg-surface px-3.5 py-2.5">
      <div className="label-eyebrow">{label}</div>
      <div
        className={cn(
          "mt-1 font-mono text-title tnum",
          tone === "pass" && "text-pass",
          tone === "warn" && "text-warn",
          tone === "muted" && "text-ink-3",
          tone === "default" && "text-ink",
        )}
      >
        {value}
      </div>
      {sub && <div className="mt-0.5 text-micro leading-relaxed text-ink-3">{sub}</div>}
    </div>
  );
}

/**
 * Reports the deployed four-state policy honestly: abstention always flatters
 * precision and recall, so coverage and the REVIEW rate are shown next to them,
 * and a coverage-adjusted floor counts every abstention as an error.
 */
export function PolicyMetricsPanel({
  metrics,
  title,
  emptyNote,
}: {
  metrics: PolicyMetrics | null;
  title: string;
  emptyNote?: string;
}) {
  const [showMethod, setShowMethod] = useState(false);

  if (!metrics || !metrics.n) {
    return (
      <div>
        <span className="label-eyebrow">{title}</span>
        <p className="mt-2 rounded-[7px] border border-line bg-raised/50 px-3 py-2.5 text-caption leading-relaxed text-ink-3">
          {emptyNote ?? "Not evaluated for this model."}
        </p>
      </div>
    );
  }

  const a = metrics.auroc;
  const ci = a && a.n_positive > 0 ? `95% CI ${a.ci_low.toFixed(3)}-${a.ci_high.toFixed(3)}` : "";

  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="label-eyebrow">{title}</span>
        <span className="font-mono text-micro text-ink-3">n = {metrics.n}</span>
      </div>

      <div className="mt-2 grid grid-cols-3 gap-px overflow-hidden rounded-[7px] border border-line bg-line max-sm:grid-cols-2">
        <Cell
          label="AUROC"
          value={a ? a.auroc.toFixed(4) : "-"}
          sub={a ? `${ci} · ${a.n_positive} defective / ${a.n_negative} normal` : undefined}
        />
        <Cell
          label="Coverage"
          value={pct(metrics.coverage, 1)}
          sub={`${metrics.decided} of ${metrics.n} decided as PASS/FAIL`}
          tone={metrics.coverage >= 0.9 ? "pass" : "warn"}
        />
        <Cell
          label="Review rate"
          value={pct(metrics.review_rate, 1)}
          sub={`${metrics.review} sent to an operator`}
          tone={metrics.review_rate <= 0.1 ? "default" : "warn"}
        />

        <Cell label="Precision (decided)" value={metrics.precision.toFixed(4)}
              sub={`${metrics.tp} TP / ${metrics.fp} FP`} />
        <Cell label="Recall (decided)" value={metrics.recall.toFixed(4)}
              sub={`${metrics.fn} missed defects`} />
        <Cell label="F1 (decided)" value={metrics.f1.toFixed(4)}
              sub="excludes REVIEW - read with coverage" />

        <Cell label="Adj. precision" value={metrics.adjusted_precision.toFixed(4)}
              sub="REVIEW counted as error" tone="muted" />
        <Cell label="Adj. recall" value={metrics.adjusted_recall.toFixed(4)}
              sub="REVIEW counted as error" tone="muted" />
        <Cell label="Adj. F1 (floor)" value={metrics.adjusted_f1.toFixed(4)}
              sub="worst case" tone="muted" />
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-micro text-ink-3">
        <span>accuracy on decided {metrics.accuracy_on_decided.toFixed(4)}</span>
        <span>
          confusion {metrics.tp}/{metrics.fp}/{metrics.fn}/{metrics.tn} (tp/fp/fn/tn)
        </span>
        <span>legacy binary F1 {metrics.binary_f1.toFixed(4)} (not deployed)</span>
        {metrics.out_of_scope > 0 && <span>out of scope {metrics.out_of_scope}</span>}
      </div>

      <button
        onClick={() => setShowMethod((v) => !v)}
        className="mt-2 flex min-h-[44px] items-center gap-1.5 text-caption text-ink-3 transition-colors hover:text-ink-2 mouse:min-h-[26px]"
      >
        <Info className="size-3.5" strokeWidth={2} />
        How these are calculated
        <ChevronDown className={cn("size-3 transition-transform", showMethod && "rotate-180")} />
      </button>
      {showMethod && (
        <p className="mt-1.5 rounded-[7px] border border-line bg-sunken px-3 py-2.5 text-caption leading-relaxed text-ink-3">
          {metrics.methodology}
        </p>
      )}
    </div>
  );
}
