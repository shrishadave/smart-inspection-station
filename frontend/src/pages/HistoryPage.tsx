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
import { dateTime, ms, pct, timeAgo } from "@/lib/format";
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
      <div className="flex flex-wrap items-center justify-between gap-2 sm:gap-3">
        <div className="flex max-w-full gap-0.5 overflow-x-auto rounded-[7px] border border-line bg-sunken p-0.5">
          {FILTERS.map((f) => (
            <button
              key={f.label}
              onClick={() => { setVerdict(f.value); setPage(0); }}
              className={cn(
                "min-h-[44px] min-w-[44px] shrink-0 rounded-[5px] px-3 text-body font-medium transition-colors mouse:min-h-0 mouse:min-w-0 mouse:py-1",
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
          <>
          {/* Phones get cards: a 10-column table cannot be made legible at 375px,
              and sideways-scrolling a table is a poor way to scan results. */}
          <ul className="divide-y divide-line sm:hidden">
            {items.map((r) => (
              <li key={r.id}>
                <button
                  onClick={() => setOpen(r)}
                  className="flex w-full items-center gap-3 px-3 py-3 text-left transition-colors hover:bg-raised/45"
                >
                  <img
                    src={artifactUrl(r.id, "overlay")}
                    alt=""
                    className="size-11 shrink-0 rounded-[5px] border border-line object-cover"
                    loading="lazy"
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-body text-ink">{r.filename}</span>
                    <span className="mt-0.5 block font-mono text-micro text-ink-3 tnum">
                      {/* An out-of-scope upload has no score on the validated
                          scale, so it is omitted rather than shown as a dash. */}
                      {[
                        `#${r.id}`,
                        r.verdict === "OUT_OF_SCOPE" ? null : r.normalized_score.toFixed(3),
                        timeAgo(r.created_at),
                      ]
                        .filter(Boolean)
                        .join("  ·  ")}
                    </span>
                  </span>
                  <VerdictBadge verdict={r.verdict} size="sm" />
                </button>
              </li>
            ))}
          </ul>

          <div className="hidden w-full overflow-x-auto sm:block">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-line bg-raised/50">
                {[
                  { h: "", cls: "" },
                  { h: "ID", cls: "hidden sm:table-cell" },
                  { h: "File", cls: "" },
                  { h: "Score", cls: "" },
                  { h: "Verdict", cls: "" },
                  { h: "Defects", cls: "hidden lg:table-cell" },
                  { h: "Area", cls: "hidden xl:table-cell" },
                  { h: "Latency", cls: "hidden xl:table-cell" },
                  { h: "When", cls: "hidden md:table-cell" },
                  { h: "", cls: "" },
                ].map(({ h, cls }, i) => (
                  <th key={i} className={cn("label-eyebrow px-2 py-2.5 font-semibold sm:px-3", cls)}>
                    {h}
                  </th>
                ))}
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
                  <td className="py-2 pl-2 sm:pl-3">
                    <img
                      src={artifactUrl(r.id, "overlay")}
                      alt=""
                      className="size-9 rounded-[4px] border border-line object-cover"
                      loading="lazy"
                    />
                  </td>
                  <td className="hidden px-3 font-mono text-caption text-ink-3 sm:table-cell">#{r.id}</td>
                  <td className="max-w-[110px] truncate px-2 text-body text-ink-2 sm:max-w-[200px] sm:px-3">{r.filename}</td>
                  <td className="px-2 font-mono text-body tnum sm:px-3">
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
                  <td className="px-2 sm:px-3"><VerdictBadge verdict={r.verdict} size="sm" /></td>
                  <td className="hidden px-3 font-mono text-body text-ink-2 tnum lg:table-cell">{r.defect_count}</td>
                  <td className="hidden px-3 font-mono text-body text-ink-2 tnum xl:table-cell">
                    {pct(r.defect_area_ratio, 2)}
                  </td>
                  <td className="hidden px-3 font-mono text-body text-ink-2 tnum xl:table-cell">{ms(r.latency_ms)}</td>
                  <td className="hidden px-3 text-caption whitespace-nowrap text-ink-3 md:table-cell">
                    {dateTime(r.created_at)}
                  </td>
                  <td className="px-3">
                    <button
                      aria-label={`Delete inspection ${r.id}`}
                      onClick={(e) => { e.stopPropagation(); del.mutate(r.id); }}
                      className="grid size-11 place-items-center rounded text-ink-3 transition-colors hover:bg-fail/10 hover:text-fail mouse:size-8"
                    >
                      <Trash2 className="size-3.5" strokeWidth={2} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          </>
        )}
      </div>

      {pages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <button
            disabled={page === 0}
            onClick={() => setPage((p) => p - 1)}
            className="min-h-[44px] rounded-[6px] border border-line bg-raised px-4 text-body text-ink-2 disabled:opacity-40 mouse:min-h-0 mouse:py-1"
          >
            Previous
          </button>
          <span className="font-mono text-caption text-ink-3 tnum">
            {page + 1} / {pages}
          </span>
          <button
            disabled={page + 1 >= pages}
            onClick={() => setPage((p) => p + 1)}
            className="min-h-[44px] rounded-[6px] border border-line bg-raised px-4 text-body text-ink-2 disabled:opacity-40 mouse:min-h-0 mouse:py-1"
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
            className="h-full w-full overflow-y-auto border-line bg-surface p-4 sm:w-[520px] sm:border-l sm:p-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <h2 className="truncate font-mono text-title text-ink">#{open.id} {open.filename}</h2>
                <p className="mt-0.5 text-caption text-ink-3">{dateTime(open.created_at)}</p>
              </div>
              <VerdictBadge verdict={open.verdict} />
            </div>

            {open.flags.length > 0 && <FlagList flags={open.flags} className="mt-4" />}

            <div className="mt-4 grid grid-cols-1 gap-2.5 xs:grid-cols-2">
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
