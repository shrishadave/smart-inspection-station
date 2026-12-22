import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export function EmptyState({
  icon: Icon,
  title,
  body,
  action,
}: {
  icon: LucideIcon;
  title: string;
  body: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-16 text-center">
      <div className="grid size-11 place-items-center rounded-full border border-line bg-raised">
        <Icon className="size-[18px] text-ink-3" strokeWidth={1.9} />
      </div>
      <div>
        <p className="text-title font-medium text-ink">{title}</p>
        <p className="mx-auto mt-1 max-w-[380px] text-body leading-relaxed text-ink-3">{body}</p>
      </div>
      {action}
    </div>
  );
}
