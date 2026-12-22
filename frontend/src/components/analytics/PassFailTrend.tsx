import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { TimeBucket } from "@/types/api";

const AXIS = { stroke: "var(--color-ink-3)", fontSize: 10, fontFamily: "var(--font-mono)" };

export function PassFailTrend({ data }: { data: TimeBucket[] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data} margin={{ top: 8, right: 6, bottom: 0, left: -10 }}>
        <defs>
          <linearGradient id="gPass" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-pass)" stopOpacity={0.35} />
            <stop offset="100%" stopColor="var(--color-pass)" stopOpacity={0.02} />
          </linearGradient>
          <linearGradient id="gFail" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-fail)" stopOpacity={0.35} />
            <stop offset="100%" stopColor="var(--color-fail)" stopOpacity={0.02} />
          </linearGradient>
          <linearGradient id="gReview" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-warn)" stopOpacity={0.35} />
            <stop offset="100%" stopColor="var(--color-warn)" stopOpacity={0.02} />
          </linearGradient>
          <linearGradient id="gOos" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--color-ink-3)" stopOpacity={0.3} />
            <stop offset="100%" stopColor="var(--color-ink-3)" stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke="var(--color-line)" vertical={false} />
        <XAxis dataKey="bucket" tick={AXIS} tickLine={false} axisLine={false}
               minTickGap={28} interval="preserveStartEnd" />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} width={34} />
        <Tooltip
          cursor={{ stroke: "var(--color-line-strong)" }}
          contentStyle={{
            background: "var(--color-overlay)",
            border: "1px solid var(--color-line-strong)",
            borderRadius: 8,
            fontSize: 11.5,
            fontFamily: "var(--font-mono)",
          }}
          labelStyle={{ color: "var(--color-ink-2)" }}
        />
        <Area isAnimationActive={false} type="monotone" dataKey="passed" name="Pass" stackId="1"
              stroke="var(--color-pass)" strokeWidth={1.6} fill="url(#gPass)" />
        <Area isAnimationActive={false} type="monotone" dataKey="failed" name="Fail" stackId="1"
              stroke="var(--color-fail)" strokeWidth={1.6} fill="url(#gFail)" />
        <Area isAnimationActive={false} type="monotone" dataKey="review" name="Review" stackId="1"
              stroke="var(--color-warn)" strokeWidth={1.6} fill="url(#gReview)" />
        <Area isAnimationActive={false} type="monotone" dataKey="out_of_scope" name="Out of scope" stackId="1"
              stroke="var(--color-ink-3)" strokeWidth={1.4} fill="url(#gOos)" />
      </AreaChart>
    </ResponsiveContainer>
  );
}
