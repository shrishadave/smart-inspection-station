import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Info, ScanLine } from "lucide-react";
import { toast } from "sonner";

import { Dropzone } from "@/components/inspection/Dropzone";
import { ResultPanel } from "@/components/inspection/ResultPanel";
import { EmptyState } from "@/components/common/EmptyState";
import { VERDICT_META, VerdictBadge } from "@/components/common/VerdictBadge";
import { api, ApiError, artifactUrl } from "@/lib/api";
import { ms, timeAgo } from "@/lib/format";
import { useProduct } from "@/products/ProductContext";
import { StatusPill } from "@/products/StatusPill";
import type { Inspection } from "@/types/api";

/** States the validated domain up front, so an unsupported upload is not a surprise. */
function ScopeNotice() {
  const { selected } = useProduct();
  if (!selected) return null;
  return (
    <div className="flex items-start gap-2.5 rounded-[9px] border border-line bg-sunken px-3.5 py-2.5">
      <Info className="mt-px size-3.5 shrink-0 text-ink-3" strokeWidth={2} />
      <p className="text-caption leading-relaxed text-ink-3">
        <span className="text-ink-2">Validated domain:</span>{" "}
        <span className="font-mono text-ink-2">{selected.name}</span> -{" "}
        {selected.description || "no description"} Anything else is reported as{" "}
        <span className="font-mono text-ink-2">OUT OF SCOPE</span> rather than judged.
        This is a behavioural check on how the anomaly map is shaped, not product
        recognition, so a different part imaged exactly like this one may not be caught.
      </p>
    </div>
  );
}

export default function InspectPage() {
  const qc = useQueryClient();
  const { selected, selectedId } = useProduct();

  const { data: engine } = useQuery({ queryKey: ["engine"], queryFn: api.engine });
  const { data: recent } = useQuery({
    queryKey: ["inspections", { limit: 8, profile: selectedId }],
    queryFn: () => api.inspections({ limit: 8, profile_id: selectedId }),
    enabled: selectedId != null,
  });

  const run = useMutation<Inspection, Error, File>({
    mutationFn: (file) => {
      if (selectedId == null) throw new Error("Select a product before inspecting");
      return api.inspect(file, selectedId);
    },
    onSuccess: (res) => {
      const meta = VERDICT_META[res.verdict] ?? VERDICT_META.OUT_OF_SCOPE;
      const blocking = res.flags.find((f) => f.severity === "blocking");
      const kind =
        res.verdict === "PASS" ? "success"
          : res.verdict === "FAIL" ? "error"
            : res.verdict === "REVIEW" ? "warning"
              : "info";
      toast[kind](`${meta.short} - ${meta.label}`, {
        description:
          blocking?.message ??
          `${res.filename} analysed in ${ms(res.latency_ms)}`,
      });
      void qc.invalidateQueries({ queryKey: ["inspections"] });
      void qc.invalidateQueries({ queryKey: ["stats"] });
    },
    onError: (err) => {
      const isEngine = err instanceof ApiError && err.status === 503;
      toast.error(isEngine ? "Inference engine unavailable" : "Inspection failed", {
        description: err.message,
      });
    },
  });

  const engineDown = engine && !engine.ready;
  // Requirement: never inspect with an untrained, unavailable or unvalidated model.
  const productBlocked = Boolean(selected && !selected.inspectable);
  const blocked = Boolean(engineDown) || productBlocked || selectedId == null;

  return (
    <div className="space-y-5">
      {productBlocked && selected && (
        <div className="flex items-start gap-3 rounded-[10px] border border-warn/30 bg-warn/[0.07] px-4 py-3">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warn" strokeWidth={2.2} />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <p className="text-body font-medium text-warn">
                {selected.name} cannot be inspected
              </p>
              <StatusPill status={selected.status} size="sm" />
            </div>
            <p className="mt-0.5 text-caption leading-relaxed text-ink-2">
              {selected.status_reason}
            </p>
          </div>
        </div>
      )}

      {engineDown && (
        <div className="flex items-start gap-3 rounded-[10px] border border-warn/30 bg-warn/[0.07] px-4 py-3">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warn" strokeWidth={2.2} />
          <div className="min-w-0">
            <p className="text-body font-medium text-warn">No inference engine is loaded</p>
            <p className="mt-0.5 text-caption leading-relaxed text-ink-2">{engine?.error}</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-[1fr_300px] gap-5 max-xl:grid-cols-1">
        <div className="space-y-3">
          <Dropzone
            onFile={(f) => run.mutate(f)}
            busy={run.isPending}
            disabled={blocked}
          />
          <ScopeNotice />
        </div>

        {/* Recent strip */}
        <div className="panel px-4 py-3.5">
          <span className="label-eyebrow">Recent</span>
          <div className="mt-2.5 space-y-1">
            {(recent?.items ?? []).slice(0, 6).map((r) => (
              <div key={r.id} className="flex items-center gap-2.5 rounded-[6px] px-1 py-1.5">
                <img
                  src={artifactUrl(r.id, "overlay")}
                  alt=""
                  className="size-8 shrink-0 rounded-[4px] border border-line object-cover"
                  loading="lazy"
                />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-mono text-mini text-ink-2">{r.filename}</p>
                  <p className="text-micro text-ink-3">{timeAgo(r.created_at)}</p>
                </div>
                <VerdictBadge verdict={r.verdict} size="sm" />
              </div>
            ))}
            {!recent?.items.length && (
              <p className="py-2 text-caption text-ink-3">Nothing inspected yet.</p>
            )}
          </div>
        </div>
      </div>

      {run.data ? (
        <ResultPanel data={run.data} />
      ) : (
        <div className="panel">
          <EmptyState
            icon={ScanLine}
            title="No part loaded"
            body="Drop an image above to run it through PatchCore. You will get an anomaly score, a defect heatmap and a PASS/FAIL verdict."
          />
        </div>
      )}
    </div>
  );
}
