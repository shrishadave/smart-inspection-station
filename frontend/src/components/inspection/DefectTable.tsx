import { compactNum } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Defect } from "@/types/api";

/**
 * Five columns have to fit a ~288px side rail on desktop. Previously the area
 * wrapped onto two lines and the confidence column was clipped off the edge, so
 * the most decision-relevant number was the one you could not read.
 *
 * Fixes: the unit moves into the header, large areas are abbreviated (the exact
 * value stays available on hover), every cell is nowrap, padding is tightened,
 * and the wrapper scrolls rather than clipping if it ever runs out of room.
 */
export function DefectTable({
  defects,
  actionable = true,
}: {
  defects: Defect[];
  /** False when the verdict is not FAIL: regions are shown, but assert nothing. */
  actionable?: boolean;
}) {
  if (defects.length === 0) {
    return (
      <p className="px-1 py-3 text-body text-ink-3">
        No regions above the minimum area threshold.
      </p>
    );
  }

  const columns = [
    { key: "n", label: "#", cls: "w-[8%]" },
    { key: "pos", label: "Position", cls: "" },
    { key: "size", label: "Size", cls: "" },
    { key: "area", label: "Area px", cls: "" },
    { key: "conf", label: "Conf.", cls: "text-right" },
  ];

  return (
    <div className="overflow-x-auto rounded-[7px] border border-line">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-line bg-raised/60">
            {columns.map((c) => (
              <th
                key={c.key}
                className={cn(
                  "label-eyebrow whitespace-nowrap px-2 py-2 font-semibold",
                  c.cls,
                )}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="font-mono text-caption">
          {defects.map((d, i) => (
            <tr key={d.id ?? i} className="border-b border-line last:border-0">
              <td className="whitespace-nowrap px-2 py-2 text-ink-3">{i + 1}</td>
              <td className="whitespace-nowrap px-2 py-2 text-ink-2">
                {d.x}, {d.y}
              </td>
              <td className="whitespace-nowrap px-2 py-2 text-ink-2">
                {d.w}x{d.h}
              </td>
              <td
                className="whitespace-nowrap px-2 py-2 text-ink-2"
                title={`${d.area_px.toLocaleString()} px`}
              >
                {d.area_px >= 10_000
                  ? compactNum(d.area_px)
                  : d.area_px.toLocaleString()}
              </td>
              <td className="whitespace-nowrap px-2 py-2 text-right">
                <span className={actionable ? "text-fail" : "text-ink-2"}>
                  {d.confidence.toFixed(3)}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
