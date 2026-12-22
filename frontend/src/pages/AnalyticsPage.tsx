import { useQuery } from "@tanstack/react-query";
import { Activity, AlertOctagon, Ban, CheckCircle2 } from "lucide-react";

import { StatCard } from "@/components/common/StatCard";
import { PassFailTrend } from "@/components/analytics/PassFailTrend";
import { ScoreHistogram } from "@/components/analytics/ScoreHistogram";
import { api } from "@/lib/api";
import { useProduct } from "@/products/ProductContext";
import { pct } from "@/lib/format";

export default function AnalyticsPage() {
  const { selected, selectedId } = useProduct();
  const summary = useQuery({
    queryKey: ["stats", "summary", selectedId],
    queryFn: () => api.summary(selectedId),
  });
  const series = useQuery({
    queryKey: ["stats", "timeseries", selectedId],
    queryFn: () => api.timeseries("hour", selectedId),
  });
  const dist = useQuery({
    queryKey: ["stats", "distribution", selectedId],
    queryFn: () => api.distribution(20, selectedId),
  });

  const s = summary.data;

  return (
    <div className="space-y-5">
      <p className="text-caption text-ink-3">
        Showing{" "}
        <span className="font-medium text-ink-2">{selected?.name ?? "all products"}</span>
        . Figures are scoped to this product only.
      </p>

      <div className="grid grid-cols-4 gap-4 max-lg:grid-cols-2 max-sm:grid-cols-1">
        <StatCard
          label="Parts judged" icon={Activity} loading={summary.isLoading}
          value={(s?.inspected ?? 0).toLocaleString()}
          sub={s ? `${s.total} uploads, ${s.out_of_scope} out of scope` : "No data yet"}
        />
        <StatCard
          label="Pass rate" icon={CheckCircle2} tone="pass" loading={summary.isLoading}
          value={s ? pct(s.pass_rate) : "-"}
          sub={s ? `${s.passed} pass / ${s.failed} fail (judged only)` : undefined}
        />
        <StatCard
          label="Needs review" icon={AlertOctagon} tone="warn" loading={summary.isLoading}
          value={(s?.review ?? 0).toLocaleString()}
          sub="Too close to the boundary to call"
        />
        <StatCard
          label="Out of scope" icon={Ban} loading={summary.isLoading}
          value={(s?.out_of_scope ?? 0).toLocaleString()}
          sub="Unsupported product or conditions"
        />
      </div>

      {Boolean(s?.out_of_scope) && (
        <p className="text-caption leading-relaxed text-ink-3">
          Pass rate is calculated over the {s?.inspected} parts the station actually
          judged. The {s?.out_of_scope} out-of-scope upload
          {s?.out_of_scope === 1 ? " is" : "s are"} excluded, because an unsupported image
          is not a failed part - counting it as one would understate yield.
        </p>
      )}

      <div className="grid grid-cols-2 gap-5 max-xl:grid-cols-1">
        <section className="panel px-4 py-3.5">
          <div className="flex items-baseline justify-between">
            <span className="label-eyebrow">Throughput by hour</span>
            <span className="font-mono text-mini text-ink-3">PASS / FAIL</span>
          </div>
          <div className="mt-3">
            {series.data?.buckets.length ? (
              <PassFailTrend data={series.data.buckets} />
            ) : (
              <div className="grid h-[240px] place-items-center text-body text-ink-3">
                Not enough data to plot yet
              </div>
            )}
          </div>
        </section>

        <section className="panel px-4 py-3.5">
          <div className="flex items-baseline justify-between">
            <span className="label-eyebrow">Anomaly score distribution</span>
            <span className="font-mono text-mini text-ink-3">
              THR {dist.data?.threshold.toFixed(3) ?? "-"}
            </span>
          </div>
          <div className="mt-3">
            {dist.data && dist.data.bins.some((b) => b.passed + b.failed > 0) ? (
              <ScoreHistogram data={dist.data} />
            ) : (
              <div className="grid h-[240px] place-items-center text-body text-ink-3">
                Not enough data to plot yet
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
