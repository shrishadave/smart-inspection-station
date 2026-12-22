import { useRef, useState } from "react";
import { ImageUp, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { bytes } from "@/lib/format";

const ACCEPT = ".png,.jpg,.jpeg,.bmp,.webp,.tif,.tiff";

export function Dropzone({
  onFile,
  busy,
  disabled,
}: {
  onFile: (file: File) => void;
  busy?: boolean;
  disabled?: boolean;
}) {
  const [over, setOver] = useState(false);
  const [picked, setPicked] = useState<File | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const take = (f?: File | null) => {
    if (!f || disabled || busy) return;
    setPicked(f);
    onFile(f);
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled && !busy) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        take(e.dataTransfer.files?.[0]);
      }}
      className={cn(
        "relative rounded-[10px] border border-dashed p-7 text-center transition-colors",
        over ? "border-brand bg-brand/[0.055]" : "border-line-strong bg-sunken",
        (disabled || busy) && "opacity-60",
      )}
    >
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        className="sr-only"
        disabled={disabled || busy}
        onChange={(e) => take(e.target.files?.[0])}
      />

      <div className="grid size-10 place-items-center rounded-full border border-line bg-raised mx-auto">
        {busy ? (
          <Loader2 className="size-[17px] animate-spin text-brand" strokeWidth={2} />
        ) : (
          <ImageUp className="size-[17px] text-ink-3" strokeWidth={1.9} />
        )}
      </div>

      <p className="mt-3 text-title font-medium text-ink">
        {busy ? "Running inference..." : "Drop a part image to inspect"}
      </p>
      <p className="mt-1 text-caption text-ink-3">
        PNG, JPG, BMP, WEBP or TIFF - up to 20 MB
      </p>

      <button
        type="button"
        onClick={() => input.current?.click()}
        disabled={disabled || busy}
        className="mt-3.5 min-h-[44px] rounded-[7px] border border-line-strong bg-raised px-4 text-body font-medium text-ink transition-colors hover:border-brand-dim hover:bg-overlay disabled:cursor-not-allowed mouse:min-h-0 sm:px-3.5 sm:py-1.5"
      >
        Choose file
      </button>

      {picked && !busy && (
        <p className="mt-3 truncate font-mono text-mini text-ink-3">
          {picked.name} - {bytes(picked.size)}
        </p>
      )}
    </div>
  );
}
