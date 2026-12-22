import {
  Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { Distribution } from "@/types/api";

const AXIS = { stroke: "var(--color-ink-3)", fontSize: 10.5, fontFamily: "var(--font-mono)" };

export function ScoreHistogram({ data }: { data: Distribution }) {
  const rows = data.bins.map((b) => ({
    bin: b.lower.toFixed(2),
    lower: b.lower,
    count: b.passed + b.failed,
    failed: b.failed,
  }));

  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: -18 }}>
        <CartesianGrid stroke="var(--color-line)" vertical={false} />
        <XAxis dataKey="bin" tick={AXIS} tickLine={false} axisLine={false} minTickGap={16} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} width={38} />
        <Tooltip
          cursor={{ fill: "rgba(255,255,255,0.035)" }}
          contentStyle={{
            background: "var(--color-overlay)",
            border: "1px solid var(--color-line-strong)",
            borderRadius: 8,
            fontSize: 11.5,
            fontFamily: "var(--font-mono)",
          }}
          labelStyle={{ color: "var(--color-ink-2)" }}
        />
        <ReferenceLine
          x={data.bins.find((b) => b.upper > data.threshold)?.lower.toFixed(2)}
          stroke="var(--color-warn)"
          strokeDasharray="3 3"
          label={{
            value: "threshold",
            position: "top",
            fill: "var(--color-warn)",
            fontSize: 10,
            fontFamily: "var(--font-mono)",
          }}
        />
        <Bar
          dataKey="count"
          name="Inspections"
          radius={[2, 2, 0, 0]}
          /* The dashboard refetches on a timer; re-animating on every poll is
             distracting, and the entry animation never settles under a headless
             virtual clock, which left charts blank in captures. */
          isAnimationActive={false}
        >
          {rows.map((r, i) => (
            <Cell
              key={i}
              fill={r.lower >= data.threshold ? "var(--color-fail)" : "var(--color-brand)"}
              fillOpacity={0.78}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
