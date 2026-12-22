import { useCallback, useEffect, useRef, useState } from "react";

/** Draggable before/after comparison between the original and an analysis layer. */
export function ImageCompare({
  baseSrc,
  overlaySrc,
  alt,
}: {
  baseSrc: string;
  overlaySrc: string;
  alt: string;
}) {
  const [pos, setPos] = useState(55);
  const [dragging, setDragging] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  const setFromClientX = useCallback((clientX: number) => {
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const next = ((clientX - rect.left) / rect.width) * 100;
    setPos(Math.min(100, Math.max(0, next)));
  }, []);

  useEffect(() => {
    if (!dragging) return;
    const move = (e: PointerEvent) => setFromClientX(e.clientX);
    const up = () => setDragging(false);
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
  }, [dragging, setFromClientX]);

  return (
    <div
      ref={ref}
      /* touch-none: the slider owns the gesture, so dragging it never scrolls
         the page underneath on a phone. */
      className="group relative touch-none select-none overflow-hidden rounded-[9px] border border-line bg-sunken"
      onPointerDown={(e) => {
        setDragging(true);
        setFromClientX(e.clientX);
      }}
    >
      <img src={baseSrc} alt={alt} className="block w-full" draggable={false} />
      <div
        className="pointer-events-none absolute inset-0 overflow-hidden"
        style={{ clipPath: `inset(0 0 0 ${pos}%)` }}
      >
        <img src={overlaySrc} alt="" className="block w-full" draggable={false} />
      </div>

      {/* handle */}
      <div
        className="pointer-events-none absolute inset-y-0 w-px bg-ink/70"
        style={{ left: `${pos}%` }}
      >
        <div className="absolute top-1/2 left-1/2 grid size-9 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border border-line-strong bg-overlay shadow-lg sm:size-7">
          <div className="flex gap-[3px]">
            <span className="h-2.5 w-px bg-ink-2" />
            <span className="h-2.5 w-px bg-ink-2" />
          </div>
        </div>
      </div>

      <span className="pointer-events-none absolute bottom-2 left-2 rounded bg-void/75 px-1.5 py-0.5 font-mono text-micro tracking-wide text-ink-2">
        ORIGINAL
      </span>
      <span className="pointer-events-none absolute right-2 bottom-2 rounded bg-void/75 px-1.5 py-0.5 font-mono text-micro tracking-wide text-ink-2">
        ANALYSIS
      </span>
    </div>
  );
}
