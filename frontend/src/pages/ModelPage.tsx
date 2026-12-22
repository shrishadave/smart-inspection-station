import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, CircuitBoard, Play } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/EmptyState";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { dateTime } from "@/lib/format";
import { useProduct } from "@/products/ProductContext";
import { StatusPill } from "@/products/StatusPill";
import { PolicyMetricsPanel } from "@/components/analytics/PolicyMetricsPanel";
import type { ModelInfo, OrientationBounds, PolicyMetrics } from "@/types/api";

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex items-center justify-between bg-surface px-3.5 py-2.5">
      <span className="text-body text-ink-2">{k}</span>
      <span className="font-mono text-body text-ink tnum">{v}</span>
    </div>
  );
}

function ModelCard({ m }: { m: ModelInfo }) {
  const metrics = m.metrics as {
    test?: PolicyMetrics;
    validation?: { policy?: PolicyMetrics };
  };
  const testPolicy = metrics.test && metrics.test.n ? metrics.test : null;
  const valPolicy = metrics.validation?.policy ?? null;
  const orientation: OrientationBounds | undefined = m.orientation;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-px overflow-hidden rounded-[7px] border border-line bg-line max-sm:grid-cols-1">
        {[
          ["Backbone", m.backbone],
          ["Layers", m.layers],
          ["Category", m.category],
          ["Input size", `${m.image_size}x${m.image_size}`],
          ["Coreset ratio", m.coreset_ratio.toFixed(3)],
          ["Trained", dateTime(m.trained_at)],
          ["Train / Val / Test", `${m.train_image_count} / ${m.val_image_count} / ${m.test_image_count}`],
          ["Image threshold", m.image_threshold.toFixed(5)],
          ["Pixel threshold", m.pixel_threshold.toFixed(5)],
          ["Score range", `${m.score_min.toFixed(3)} - ${m.score_max.toFixed(3)}`],
        ].map(([k, v]) => (
          <div key={k} className="flex items-center justify-between bg-surface px-3.5 py-2.5">
            <span className="text-body text-ink-2">{k}</span>
            <span className="font-mono text-body text-ink tnum">{v}</span>
          </div>
        ))}
      </div>

      <div>
        <div className="flex items-baseline justify-between">
          <span className="label-eyebrow">Decision bounds</span>
          <span className="font-mono text-micro text-ink-3">FITTED ON VALIDATION</span>
        </div>
        <div className="mt-2 grid grid-cols-2 gap-px overflow-hidden rounded-[7px] border border-line bg-line max-sm:grid-cols-1">
          {[
            ["PASS below", m.image_threshold.toFixed(4), "text-pass"],
            ["FAIL at or above", m.image_threshold.toFixed(4), "text-fail"],
            [
              "REVIEW band",
              `${m.review_low.toFixed(4)} - ${m.review_high.toFixed(4)}`,
              "text-warn",
            ],
            [
              "OUT OF SCOPE",
              `score >= ${m.ood_score_threshold.toFixed(2)} or area >= ${(m.ood_area_threshold * 100).toFixed(0)}%`,
              "text-ink-2",
            ],
          ].map(([k, v, tone]) => (
            <div key={k} className="flex items-center justify-between gap-3 bg-surface px-3.5 py-2.5">
              <span className="text-body text-ink-2">{k}</span>
              <span className={cn("font-mono text-body tnum", tone)}>{v}</span>
            </div>
          ))}
        </div>
        <p className="mt-2 text-caption leading-relaxed text-ink-3">
          Validated domain: top-down views of the{" "}
          <span className="font-mono text-ink-2">MVTec AD {m.category}</span> opening,
          square frame, controlled lighting. The out-of-scope gates sit above the most
          extreme score and defect area seen during validation, so a different product or
          viewpoint is reported as unsupported rather than judged as defective.
        </p>
      </div>

      <PolicyMetricsPanel
        metrics={testPolicy}
        title="Held-out test - deployed policy"
        emptyNote={
          "No held-out test evaluation for this model. The test split is read only "
          + "once a model has been selected on validation, so candidates that were "
          + "not selected have none."
        }
      />

      <PolicyMetricsPanel
        metrics={valPolicy}
        title="Validation - used for calibration"
        emptyNote="This model predates per-policy metric reporting."
      />

      <div>
        <span className="label-eyebrow">Orientation protection</span>
        {orientation?.enabled ? (
          <div className="mt-2 grid grid-cols-2 gap-px overflow-hidden rounded-[7px] border border-line bg-line max-sm:grid-cols-1">
            <Row k="Supported rotation" v={`+/- ${orientation.tolerance_deg.toFixed(0)} deg`} />
            <Row k="Reference angle" v={`${orientation.angle_center.toFixed(1)} deg`} />
            <Row k="Elongation" v={orientation.elongation_mean.toFixed(2)} />
            <Row k="Reference images" v={String(orientation.n_reference)} />
          </div>
        ) : (
          <p className="mt-2 rounded-[7px] border border-line bg-raised/50 px-3 py-2.5 text-caption leading-relaxed text-ink-3">
            {orientation?.source
              ?? "Not calibrated for this model; orientation is not enforced."}
          </p>
        )}
        {orientation?.enabled && (
          <p className="mt-1.5 text-caption leading-relaxed text-ink-3">
            {orientation.source}. A recognisable part rotated beyond this is returned as
            REVIEW with <span className="font-mono text-ink-2">misaligned_product</span>,
            not as a defect.
          </p>
        )}
      </div>
    </div>
  );
}

export default function ModelPage() {
  const qc = useQueryClient();
  const { selected, selectedId } = useProduct();
  // Only ever this product's models: the endpoint is scoped server-side too.
  const models = useQuery({
    queryKey: ["profiles", selectedId, "models"],
    queryFn: () => api.profileModels(selectedId as number),
    enabled: selectedId != null,
  });
  const status = useQuery({
    queryKey: ["train", "status"],
    queryFn: api.trainStatus,
    refetchInterval: (q) => (q.state.data?.state === "running" ? 2000 : false),
  });

  const start = useMutation({
    mutationFn: () => api.trainProfile(selectedId as number),
    onSuccess: () => {
      toast.info("Training started", {
        description: `PatchCore fit for ${selected?.name ?? "this product"} (CPU)`,
      });
      void qc.invalidateQueries({ queryKey: ["train"] });
    },
    onError: (e: Error) => toast.error("Could not start training", { description: e.message }),
  });

  // "Running" only blocks this page when it is THIS product being trained;
  // a run for another product still blocks the button, since the CPU is shared.
  const running = status.data?.state === "running";
  const trainingThis = running && status.data?.profile_id === selectedId;
  const active = models.data?.find((m) => m.is_active);

  // When a run finishes, pull the newly registered model (and engine state) in.
  // This must be an effect, not a render-time invalidate, or React re-renders in a loop.
  const finishedModelId = status.data?.state === "done" ? status.data.model_id : null;
  useEffect(() => {
    if (finishedModelId == null) return;
    void qc.invalidateQueries({ queryKey: ["profiles"] });
    void qc.invalidateQueries({ queryKey: ["engine"] });
  }, [finishedModelId, qc]);


  return (
    <div className="grid grid-cols-[minmax(0,1fr)_360px] gap-5 max-xl:grid-cols-1">
      <section className="panel px-4 py-3.5">
        <div className="flex items-center justify-between">
          <span className="label-eyebrow">
            Active model{selected ? ` - ${selected.name}` : ""}
          </span>
          {selected && <StatusPill status={selected.status} size="sm" />}
        </div>
        <div className="mt-3">
          {active ? (
            <ModelCard m={active} />
          ) : (
            <EmptyState
              icon={Boxes}
              title="No trained model"
              body={
                selected
                  ? `Train PatchCore for ${selected.name}. Thresholds are calibrated on a validation split, and metrics are reported on a held-out test split. This model will only ever be used for this product.`
                  : "Select a product first."
              }
            />
          )}
        </div>
      </section>

      <aside className="flex flex-col gap-5">
        <div className="panel px-4 py-3.5">
          <span className="label-eyebrow">Training</span>
          <p className="mt-2 text-caption leading-relaxed text-ink-2">
            Fits PatchCore ({selected?.backbone ?? "resnet18"},{" "}
            {selected?.layers ?? "layer2+layer3"}) on this product&apos;s normal images,
            then calibrates image and pixel thresholds independently on its own
            validation split. One product trains at a time.
          </p>
          <button
            onClick={() => start.mutate()}
            disabled={running || start.isPending || selectedId == null}
            className={cn(
              "mt-3 flex min-h-[44px] w-full items-center justify-center gap-2 rounded-[7px] px-3 text-body font-semibold transition-colors",
              running
                ? "cursor-not-allowed border border-line bg-raised text-ink-3"
                : "bg-brand text-[#04110f] hover:bg-brand/90",
            )}
          >
            <Play className="size-3.5" strokeWidth={2.4} />
            {trainingThis
              ? "Training this product"
              : running
                ? "Another product is training"
                : "Start training run"}
          </button>

          {status.data && status.data.state !== "idle" && (
            <div className="mt-3.5">
              <div className="flex items-center justify-between">
                <span className="font-mono text-mini tracking-wide text-ink-2">
                  {(status.data.stage ?? "").toUpperCase()}
                </span>
                <span className="font-mono text-mini text-ink-3 tnum">
                  {Math.round(status.data.progress * 100)}%
                </span>
              </div>
              <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-raised">
                <div
                  className={cn(
                    "h-full rounded-full transition-[width] duration-500",
                    status.data.state === "error" ? "bg-fail" : "bg-brand",
                  )}
                  style={{ width: `${Math.max(2, status.data.progress * 100)}%` }}
                />
              </div>
              {status.data.message && (
                <p
                  className={cn(
                    "mt-2 text-mini leading-relaxed",
                    status.data.state === "error" ? "text-fail" : "text-ink-3",
                  )}
                >
                  {status.data.message}
                </p>
              )}
            </div>
          )}
        </div>

        {status.data?.log?.length ? (
          <div className="panel px-4 py-3.5">
            <span className="label-eyebrow">Run log</span>
            <pre className="mt-2 max-h-[260px] overflow-auto font-mono text-mini leading-relaxed whitespace-pre-wrap text-ink-3">
              {status.data.log.join("\n")}
            </pre>
          </div>
        ) : null}

        {(models.data?.length ?? 0) > 1 && (
          <div className="panel px-4 py-3.5">
            <span className="label-eyebrow">All models</span>
            <div className="mt-2 space-y-1">
              {models.data!.map((m) => (
                <button
                  key={m.id}
                  onClick={async () => {
                    await api.activateProfileModel(selectedId as number, m.id);
                    void qc.invalidateQueries({ queryKey: ["profiles"] });
                    void qc.invalidateQueries({ queryKey: ["engine"] });
                    toast.success(`Model #${m.id} activated`);
                  }}
                  className={cn(
                    "flex min-h-[44px] w-full items-center gap-2 rounded-[6px] border px-2.5 text-left transition-colors mouse:min-h-0 mouse:py-1.5",
                    m.is_active
                      ? "border-brand-dim bg-brand/5"
                      : "border-line hover:bg-raised",
                  )}
                >
                  <CircuitBoard className="size-3.5 shrink-0 text-ink-3" strokeWidth={2} />
                  <span className="flex-1 truncate font-mono text-mini text-ink-2">{m.name}</span>
                  {m.is_active && (
                    <span className="font-mono text-micro text-brand">ACTIVE</span>
                  )}
                </button>
              ))}
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
