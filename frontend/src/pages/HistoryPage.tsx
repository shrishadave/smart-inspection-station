import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/EmptyState";
import { VerdictBadge } from "@/components/common/VerdictBadge";
import { FlagList } from "@/components/common/FlagList";
import { DefectTable } from "@/components/inspection/DefectTable";
import { api, artifactUrl } from "@/lib/api";
import { useProduct } from "@/products/ProductContext";
import { cn } from "@/lib/utils";
import { dateTime, ms, pct } from "@/lib/format";
import type { Inspection, Verdict } from "@/types/api";

const PAGE = 20;
const FILTERS: { label: string; value: Verdict | "" }[] = [
  { label: "All", value: "" },
  { label: "Pass", value: "PASS" },
  { label: "Fail", value: "FAIL" },
  { label: "Review", value: "REVIEW" },
  { label: "Out of scope", value: "OUT_OF_SCOPE" },
];

export default function HistoryPage() {
  const qc = useQueryClient();
  const { selected, selectedId } = useProduct();
  const [verdict, setVerdict] = useState<Verdict | "">("");
  const [page, setPage] = useState(0);
  const [open, setOpen] = useState<Inspection | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["inspections", { verdict, page, profile: selectedId }],
    queryFn: () => api.inspections({
      limit: PAGE, offset: page * PAGE,
      verdict: verdict || undefined, profile_id: selectedId,
    }),
    enabled: selectedId != null,
  });

  const del = useMutation({
    mutationFn: (id: number) => api.deleteInspection(id),
    onSuccess: () => {
      toast.success("Inspection deleted");
      setOpen(null);
      void qc.invalidateQueries({ queryKey: ["inspections"] });
      void qc.invalidateQueries({ queryKey: ["stats"] });
    },
    onError: (e: Error) => toast.error("Delete failed", { description: e.message }),
  });

  // Close the detail drawer on Escape.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE));

  return (
    <div className="space-y-4">
      {/* filter bar */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex gap-0.5 rounded-[7px] border border-line bg-sunken p-0.5">
          {FILTERS.map((f) => (
            <button
              key={f.label}
              onClick={() => { setVerdict(f.value); setPage(0); }}
              className={cn(
                "rounded-[5px] px-3 py-1 text-body font-medium transition-colors",
                verdict === f.value ? "bg-raised text-ink" : "text-ink-3 hover:text-ink-2",
              )}
            >
              {f.label}
            </button>
          ))}
        </div>
        <span className="font-mono text-mini text-ink-3 tnum">
          {selected?.name ?? "all products"} · {total.toLocaleString()} record
          {total === 1 ? "" : "s"}
        </span>
      </div>

      <div className="panel overflow-hidden">
        {isLoading ? (
          <div className="space-y-px p-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-11 animate-pulse rounded bg-raised/70" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <EmptyState
            icon={History}
            title="No inspections recorded"
            body="Run a part on the Inspect screen and it will appear here with its score, verdict and defect map."
          />
        ) : (
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-line bg-raised/50">
                {["", "ID", "File", "Score", "Verdict", "Defects", "Area", "Latency", "When", ""].map(
                  (h, i) => (
                    <th key={i} className="label-eyebrow px-3 py-2.5 font-semibold">{h}</th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr
                  key={r.id}
                  tabIndex={0}
                  aria-label={`Inspection ${r.id}, ${r.verdict}`}
                  onClick={() => setOpen(r)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setOpen(r);
                    }
                  }}
                  className="cursor-pointer border-b border-line transition-colors last:border-0 hover:bg-raised/45"
                >
                  <td className="py-2 pl-3">
                    <img
                      src={artifactUrl(r.id, "overlay")}
                      alt=""
                      className="size-9 rounded-[4px] border border-line object-cover"
                      loading="lazy"
                    />
                  </td>
                  <td className="px-3 font-mono text-caption text-ink-3">#{r.id}</td>
                  <td className="max-w-[200px] truncate px-3 text-body text-ink-2">{r.filename}</td>
                  <td className="px-3 font-mono text-body tnum">
                    <span
                      className={
                        r.verdict === "FAIL"
                          ? "text-fail"
                          : r.verdict === "REVIEW"
                            ? "text-warn"
                            : r.verdict === "OUT_OF_SCOPE"
                              ? "text-ink-3"
                              : "text-ink"
                      }
                    >
                      {r.verdict === "OUT_OF_SCOPE" ? "-" : r.normalized_score.toFixed(3)}
                    </span>
                  </td>
                  <td className="px-3"><VerdictBadge verdict={r.verdict} size="sm" /></td>
                  <td className="px-3 font-mono text-body text-ink-2 tnum">{r.defect_count}</td>
                  <td className="px-3 font-mono text-body text-ink-2 tnum">
                    {pct(r.defect_area_ratio, 2)}
                  </td>
                  <td className="px-3 font-mono text-body text-ink-2 tnum">{ms(r.latency_ms)}</td>
                  <td className="px-3 text-caption whitespace-nowrap text-ink-3">
                    {dateTime(r.created_at)}
                  </td>
                  <td className="px-3">
                    <button
                      aria-label={`Delete inspection ${r.id}`}
                      onClick={(e) => { e.stopPropagation(); del.mutate(r.id); }}
                      className="rounded p-1 text-ink-3 transition-colors hover:bg-fail/10 hover:text-fail"
                    >
                      <Trash2 className="size-3.5" strokeWidth={2} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {pages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <button
            disabled={page === 0}
            onClick={() => setPage((p) => p - 1)}
            className="rounded-[6px] border border-line bg-raised px-3 py-1 text-body text-ink-2 disabled:opacity-40"
          >
            Previous
          </button>
          <span className="font-mono text-caption text-ink-3 tnum">
            {page + 1} / {pages}
          </span>
          <button
            disabled={page + 1 >= pages}
            onClick={() => setPage((p) => p + 1)}
            className="rounded-[6px] border border-line bg-raised px-3 py-1 text-body text-ink-2 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      )}

      {/* detail drawer */}
      {open && (
        <div
          className="fixed inset-0 z-40 flex justify-end bg-void/70 backdrop-blur-sm"
          onClick={() => setOpen(null)}
        >
          <aside
            role="dialog"
            aria-modal="true"
            aria-label={`Inspection ${open.id} detail`}
            className="h-full w-[520px] max-w-full overflow-y-auto border-l border-line bg-surface p-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="font-mono text-title text-ink">#{open.id} {open.filename}</h2>
                <p className="mt-0.5 text-caption text-ink-3">{dateTime(open.created_at)}</p>
              </div>
              <VerdictBadge verdict={open.verdict} />
            </div>

            {open.flags.length > 0 && <FlagList flags={open.flags} className="mt-4" />}

            <div className="mt-4 grid grid-cols-2 gap-2.5">
              {(["original", "overlay", "heatmap", "mask"] as const).map((k) => (
                <figure key={k} className="overflow-hidden rounded-[7px] border border-line">
                  <img src={artifactUrl(open.id, k)} alt={k} className="block w-full" />
                  <figcaption className="label-eyebrow border-t border-line bg-raised/60 px-2 py-1">
                    {k}
                  </figcaption>
                </figure>
              ))}
            </div>

            <dl className="mt-4 divide-y divide-line rounded-[7px] border border-line">
              {[
                ["Raw score", open.anomaly_score.toFixed(5)],
                ["Normalized", open.normalized_score.toFixed(4)],
                ["Image threshold", open.image_threshold.toFixed(5)],
                ["Pixel threshold", open.pixel_threshold.toFixed(5)],
                ["Defect area", `${open.defect_area_px.toLocaleString()} px`],
                ["Latency", ms(open.latency_ms)],
                ["Engine", open.engine],
                ["Source", open.cropped ? `${open.source_w}x${open.source_h} (cropped)` : "as supplied"],
                ["Model", open.model_id ? `#${open.model_id}` : "-"],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between px-3 py-2">
                  <dt className="text-body text-ink-2">{k}</dt>
                  <dd className="font-mono text-body text-ink tnum">{v}</dd>
                </div>
              ))}
            </dl>

            <div className="mt-4">
              <span className="label-eyebrow">Defect regions</span>
              <div className="mt-2"><DefectTable defects={open.defects} /></div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
