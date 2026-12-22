import { useState } from "react";
import { Clock, Crop, Gauge, Layers, Ruler } from "lucide-react";

import { ImageCompare } from "./ImageCompare";
import { ScoreGauge } from "./ScoreGauge";
import { DefectTable } from "./DefectTable";
import { VERDICT_META, VerdictBadge } from "@/components/common/VerdictBadge";
import { FlagList } from "@/components/common/FlagList";
import { artifactUrl } from "@/lib/api";
import { cn } from "@/lib/utils";
import { ms, pct } from "@/lib/format";
import type { ArtifactKind, Inspection } from "@/types/api";

const LAYERS: { key: ArtifactKind; label: string }[] = [
  { key: "overlay", label: "Overlay" },
  { key: "heatmap", label: "Heatmap" },
  { key: "mask", label: "Mask" },
  { key: "original", label: "Original" },
];

export function ResultPanel({ data }: { data: Inspection }) {
  const [layer, setLayer] = useState<ArtifactKind>("overlay");
  const meta = VERDICT_META[data.verdict] ?? VERDICT_META.OUT_OF_SCOPE;
  const fail = data.verdict === "FAIL";
  const outOfScope = data.verdict === "OUT_OF_SCOPE";
  const review = data.verdict === "REVIEW";
  // Only FAIL asserts real defects. For the other outcomes the regions are just
  // where the model reacted, and must not be labelled as defects.
  const regionLabel = fail ? "Defect regions" : "Anomalous regions";

  return (
    <div className="grid grid-cols-[minmax(0,1fr)_320px] gap-5 max-xl:grid-cols-1">
      {/* ---------- viewport ---------- */}
      <section className="panel overflow-hidden">
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="label-eyebrow">Viewport</span>
            <span className="truncate font-mono text-mini text-ink-3">{data.filename}</span>
          </div>
          <div className="flex shrink-0 gap-0.5 rounded-[7px] border border-line bg-sunken p-0.5">
            {LAYERS.map((l) => (
              <button
                key={l.key}
                onClick={() => setLayer(l.key)}
                className={cn(
                  "rounded-[5px] px-2.5 py-1 text-mini font-medium transition-colors",
                  layer === l.key
                    ? "bg-raised text-ink"
                    : "text-ink-3 hover:text-ink-2",
                )}
              >
                {l.label}
              </button>
            ))}
          </div>
        </header>

        <div className="grid-backdrop p-4">
          {layer === "overlay" ? (
            <ImageCompare
              baseSrc={artifactUrl(data.id, "original")}
              overlaySrc={artifactUrl(data.id, "overlay")}
              alt={data.filename}
            />
          ) : (
            <img
              src={artifactUrl(data.id, layer)}
              alt={`${layer} for ${data.filename}`}
              className="block w-full rounded-[9px] border border-line"
            />
          )}
        </div>
      </section>

      {/* ---------- verdict + metrics ---------- */}
      <aside className="flex flex-col gap-5">
        <div
          className={cn(
            "panel flex flex-col items-center px-4 py-5",
            fail && "border-fail/25",
            data.verdict === "PASS" && "border-pass/25",
            review && "border-warn/30",
            outOfScope && "border-ink-3/30",
          )}
        >
          <VerdictBadge verdict={data.verdict} size="lg" />
          <p className="mt-2 text-center text-caption font-medium text-ink">{meta.label}</p>

          {outOfScope ? (
            <p className="mt-3 text-center text-caption leading-relaxed text-ink-3">
              This image is outside the model&apos;s validated domain, so no pass or fail
              judgement is made. The score below is shown for reference only.
            </p>
          ) : (
            <div className="mt-4">
              <ScoreGauge
                value={data.normalized_score}
                threshold={data.normalized_threshold}
                fail={fail || review}
              />
            </div>
          )}

          <p className="mt-2 text-center text-caption leading-relaxed text-ink-3">
            {fail
              ? `${data.defect_count} defect region${data.defect_count === 1 ? "" : "s"} above threshold`
              : outOfScope
                ? `Anomaly covers ${pct(data.defect_area_ratio, 1)} of the frame`
                : review
                  ? "Score is too close to the decision boundary to call"
                  : "No anomalous regions detected"}
          </p>
        </div>

        {data.flags.length > 0 && <FlagList flags={data.flags} />}

        <div className="panel divide-y divide-line">
          {[
            { icon: Gauge, label: "Raw score", value: data.anomaly_score.toFixed(4) },
            { icon: Clock, label: "Latency", value: ms(data.latency_ms) },
            { icon: Layers, label: "Defect area", value: pct(data.defect_area_ratio, 3) },
            { icon: Ruler, label: "Inspected", value: `${data.image_w}x${data.image_h}` },
            ...(data.cropped
              ? [{
                  icon: Crop,
                  label: "Source",
                  value: `${data.source_w}x${data.source_h}`,
                }]
              : []),
          ].map(({ icon: Icon, label, value }) => (
            <div key={label} className="flex items-center justify-between px-4 py-2.5">
              <span className="flex items-center gap-2 text-body text-ink-2">
                <Icon className="size-3.5 text-ink-3" strokeWidth={2} />
                {label}
              </span>
              <span className="font-mono text-body text-ink tnum">{value}</span>
            </div>
          ))}
        </div>

        <div className="panel px-4 py-3.5">
          <span className="label-eyebrow">{regionLabel}</span>
          <div className="mt-2.5">
            <DefectTable defects={data.defects} actionable={fail} />
          </div>
        </div>
      </aside>
    </div>
  );
}
