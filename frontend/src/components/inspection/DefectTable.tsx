import type { Defect } from "@/types/api";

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

  return (
    <div className="overflow-hidden rounded-[7px] border border-line">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-line bg-raised/60">
            {["#", "Position", "Size", "Area", "Conf."].map((h) => (
              <th key={h} className="label-eyebrow px-3 py-2 font-semibold">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="font-mono text-caption">
          {defects.map((d, i) => (
            <tr key={d.id ?? i} className="border-b border-line last:border-0">
              <td className="px-3 py-2 text-ink-3">{i + 1}</td>
              <td className="px-3 py-2 text-ink-2">
                {d.x}, {d.y}
              </td>
              <td className="px-3 py-2 text-ink-2">
                {d.w}x{d.h}
              </td>
              <td className="px-3 py-2 text-ink-2">{d.area_px.toLocaleString()} px</td>
              <td className="px-3 py-2">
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
