import { cn } from "@/lib/utils";

interface Props {
  /** 0-1 normalized anomaly score. */
  value: number;
  /** 0-1 normalized decision threshold. */
  threshold: number;
  fail: boolean;
  size?: number;
}

const START = -210; // degrees
const SWEEP = 240;

function polar(cx: number, cy: number, r: number, deg: number) {
  const rad = (deg * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}

function arcPath(cx: number, cy: number, r: number, from: number, to: number) {
  const a = polar(cx, cy, r, from);
  const b = polar(cx, cy, r, to);
  const large = Math.abs(to - from) > 180 ? 1 : 0;
  return `M ${a.x} ${a.y} A ${r} ${r} 0 ${large} 1 ${b.x} ${b.y}`;
}

/** Semicircular arc gauge: anomaly score against its calibrated threshold. */
export function ScoreGauge({ value, threshold, fail, size = 176 }: Props) {
  const v = Math.min(Math.max(value, 0), 1);
  const t = Math.min(Math.max(threshold, 0), 1);
  const cx = size / 2;
  const cy = size / 2;
  const r = size / 2 - 16;
  const stroke = 9;

  const endDeg = START + SWEEP * v;
  const thrDeg = START + SWEEP * t;
  const tickOuter = polar(cx, cy, r + stroke / 2 + 3, thrDeg);
  const tickInner = polar(cx, cy, r - stroke / 2 - 3, thrDeg);

  return (
    <div className="relative" style={{ width: size, height: size }}>
      <svg width={size} height={size} role="img"
           aria-label={`Anomaly score ${v.toFixed(3)}, threshold ${t.toFixed(3)}`}>
        {/* track */}
        <path
          d={arcPath(cx, cy, r, START, START + SWEEP)}
          fill="none" stroke="var(--color-line)" strokeWidth={stroke} strokeLinecap="round"
        />
        {/* value */}
        {v > 0.001 && (
          <path
            d={arcPath(cx, cy, r, START, endDeg)}
            fill="none"
            stroke={fail ? "var(--color-fail)" : "var(--color-pass)"}
            strokeWidth={stroke}
            strokeLinecap="round"
            style={{ transition: "stroke 200ms ease" }}
          />
        )}
        {/* threshold tick */}
        <line
          x1={tickInner.x} y1={tickInner.y} x2={tickOuter.x} y2={tickOuter.y}
          stroke="var(--color-ink-2)" strokeWidth={2} strokeLinecap="round"
        />
      </svg>

      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="label-eyebrow">Anomaly</span>
        <span
          className={cn(
            "font-mono text-display font-semibold leading-none tracking-tight tnum",
            fail ? "text-fail" : "text-pass",
          )}
        >
          {v.toFixed(3)}
        </span>
        <span className="mt-1.5 font-mono text-micro tracking-wide text-ink-3">
          THR {t.toFixed(3)}
        </span>
      </div>
    </div>
  );
}
