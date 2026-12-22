import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Check, Package, Play, Plus, X } from "lucide-react";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/EmptyState";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { dateTime } from "@/lib/format";
import { useProduct } from "@/products/ProductContext";
import { StatusPill } from "@/products/StatusPill";
import type { ProductProfile, TrainStatus } from "@/types/api";

/** Show only the tail of a dataset path: the absolute prefix is machine-specific
 *  noise, and screenshots of this screen should not carry a local home directory. */
function shortPath(path: string, keep = 3): string {
  const parts = path.split(/[\\/]+/).filter(Boolean);
  if (parts.length <= keep) return parts.join("/");
  return `.../${parts.slice(-keep).join("/")}`;
}

function Field({ label, value, mono = true }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3 bg-surface px-3.5 py-2">
      <span className="text-body text-ink-2">{label}</span>
      <span className={cn("text-body text-ink tnum", mono && "font-mono")}>{value}</span>
    </div>
  );
}

function ProductCard({
  p,
  training,
  onTrain,
  onSelect,
  onArchive,
  isSelected,
}: {
  p: ProductProfile;
  training: TrainStatus | undefined;
  onTrain: () => void;
  onSelect: () => void;
  onArchive: () => void;
  isSelected: boolean;
}) {
  const isTrainingThis = training?.state === "running" && training.profile_id === p.id;
  const busy = training?.state === "running";

  return (
    <section
      className={cn(
        "panel flex flex-col overflow-hidden",
        isSelected ? "border-brand-dim" : "border-line",
      )}
    >
      <header className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="truncate text-title font-semibold text-ink">{p.name}</h2>
            {p.is_builtin && (
              <span className="rounded border border-line px-1.5 py-px font-mono text-micro text-ink-3">
                BUILT-IN
              </span>
            )}
          </div>
          <p className="mt-0.5 font-mono text-micro text-ink-3">{p.slug}</p>
        </div>
        <StatusPill status={isTrainingThis ? "training" : p.status} />
      </header>

      <div className="flex-1 px-4 py-3.5">
        <p className="text-caption leading-relaxed text-ink-2">{p.description}</p>

        <p
          className={cn(
            "mt-2.5 rounded-[7px] border px-3 py-2 text-caption leading-relaxed",
            p.inspectable
              ? "border-line bg-raised/50 text-ink-3"
              : "border-warn/30 bg-warn/[0.07] text-warn",
          )}
        >
          {isTrainingThis ? training?.message ?? "Training in progress" : p.status_reason}
        </p>

        <div className="mt-3 grid grid-cols-2 gap-px overflow-hidden rounded-[7px] border border-line bg-line">
          <Field label="Backbone" value={p.backbone} />
          <Field label="Layers" value={p.layers} />
          <Field label="Input" value={`${p.image_size}x${p.image_size}`} />
          <Field label="Coreset" value={p.coreset_ratio.toFixed(3)} />
          <Field label="Models" value={String(p.model_count)} />
          <Field label="Min area" value={`${p.min_defect_area} px`} />
          <Field
            label="Test AUROC"
            value={p.test_auroc != null ? p.test_auroc.toFixed(4) : "-"}
          />
          <Field label="Test F1" value={p.test_f1 != null ? p.test_f1.toFixed(4) : "-"} />
        </div>

        <p className="mt-2 truncate font-mono text-micro text-ink-3" title={p.dataset_path}>
          {p.dataset_present ? "dataset: " : "dataset missing: "}
          {shortPath(p.dataset_path)}
        </p>
        {p.trained_at && (
          <p className="mt-1 font-mono text-micro text-ink-3">
            trained {dateTime(p.trained_at)}
          </p>
        )}
      </div>

      <footer className="flex items-center gap-2 border-t border-line px-4 py-3">
        <button
          onClick={onSelect}
          disabled={isSelected}
          className={cn(
            "flex min-h-[44px] items-center gap-1.5 rounded-[7px] px-3.5 text-body font-medium transition-colors mouse:min-h-0 mouse:py-1.5",
            isSelected
              ? "cursor-default border border-brand-dim bg-brand/10 text-brand"
              : "border border-line bg-raised text-ink-2 hover:text-ink",
          )}
        >
          {isSelected && <Check className="size-3.5" strokeWidth={3} />}
          {isSelected ? "Selected" : "Select"}
        </button>
        <button
          onClick={onTrain}
          disabled={busy || !p.dataset_present}
          title={!p.dataset_present ? "Fetch the dataset first" : undefined}
          className="flex min-h-[44px] items-center gap-1.5 rounded-[7px] bg-brand px-3.5 text-body font-semibold text-[#04110f] transition-colors hover:bg-brand/90 disabled:cursor-not-allowed disabled:bg-raised disabled:text-ink-3 mouse:min-h-0 mouse:py-1.5"
        >
          <Play className="size-3.5" strokeWidth={2.4} />
          {isTrainingThis ? "Training..." : p.model_count ? "Retrain" : "Train"}
        </button>
        <div className="flex-1" />
        {!p.is_builtin && (
          <button
            onClick={onArchive}
            className="grid size-11 place-items-center rounded text-ink-3 transition-colors hover:bg-fail/10 hover:text-fail mouse:size-8"
            aria-label={`Archive ${p.name}`}
          >
            <Archive className="size-3.5" strokeWidth={2} />
          </button>
        )}
      </footer>
    </section>
  );
}

function NewProductDialog({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [form, setForm] = useState({
    slug: "", name: "", category: "", description: "", coreset_ratio: 0.01,
  });

  const create = useMutation({
    mutationFn: () => api.createProfile(form),
    onSuccess: (p) => {
      toast.success(`Product "${p.name}" created`, {
        description: "Fetch its dataset, then train it before inspecting.",
      });
      void qc.invalidateQueries({ queryKey: ["profiles"] });
      onClose();
    },
    onError: (e: Error) => toast.error("Could not create product", { description: e.message }),
  });

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-end bg-void/70 p-3 backdrop-blur-sm sm:place-items-center sm:p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Add product profile"
        className="max-h-[92vh] w-full overflow-y-auto rounded-[11px] border border-line-strong bg-surface sm:w-[460px]"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between border-b border-line px-4 py-3">
          <h2 className="text-title font-semibold text-ink">Add product profile</h2>
          <button onClick={onClose} aria-label="Close" className="text-ink-3 hover:text-ink">
            <X className="size-4" strokeWidth={2} />
          </button>
        </header>

        <div className="space-y-3 px-4 py-4">
          {([
            ["name", "Display name", "Bearing housing"],
            ["slug", "Slug", "bearing-housing"],
            ["category", "MVTec category", "screw"],
          ] as const).map(([key, label, placeholder]) => (
            <label key={key} className="block">
              <span className="label-eyebrow">{label}</span>
              <input
                value={form[key]}
                placeholder={placeholder}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                className="mt-1.5 min-h-[44px] w-full rounded-[7px] border border-line bg-sunken px-3 text-body text-ink outline-none focus:border-brand-dim"
              />
            </label>
          ))}
          <label className="block">
            <span className="label-eyebrow">Description</span>
            <textarea
              rows={2}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="mt-1.5 w-full resize-none rounded-[7px] border border-line bg-sunken px-3 py-2 text-body text-ink outline-none focus:border-brand-dim"
            />
          </label>

          <p className="rounded-[7px] border border-line bg-raised/50 px-3 py-2 text-caption leading-relaxed text-ink-3">
            This release trains from MVTec AD categories. The dataset must be fetched
            with <span className="font-mono text-ink-2">scripts/fetch_mvtec.py</span>{" "}
            before the product can be trained. Custom image folders are planned for the
            next release.
          </p>
        </div>

        <footer className="flex justify-end gap-2 border-t border-line px-4 py-3">
          <button
            onClick={onClose}
            className="min-h-[44px] rounded-[7px] border border-line bg-raised px-4 text-body text-ink-2 mouse:min-h-0 mouse:py-1.5"
          >
            Cancel
          </button>
          <button
            onClick={() => create.mutate()}
            disabled={!form.slug || !form.name || !form.category || create.isPending}
            className="min-h-[44px] rounded-[7px] bg-brand px-4 text-body font-semibold text-[#04110f] disabled:cursor-not-allowed disabled:bg-raised disabled:text-ink-3 mouse:min-h-0 mouse:py-1.5"
          >
            Create product
          </button>
        </footer>
      </div>
    </div>
  );
}

export default function ProductsPage() {
  const qc = useQueryClient();
  const { profiles, selectedId, select, isLoading } = useProduct();
  const [adding, setAdding] = useState(false);

  const { data: training } = useQuery({
    queryKey: ["train", "status"],
    queryFn: api.trainStatus,
    refetchInterval: (q) => (q.state.data?.state === "running" ? 2000 : 8000),
  });

  const train = useMutation({
    mutationFn: (id: number) => api.trainProfile(id),
    onSuccess: () => {
      toast.info("Training started", { description: "This station trains one product at a time." });
      void qc.invalidateQueries({ queryKey: ["train"] });
      void qc.invalidateQueries({ queryKey: ["profiles"] });
    },
    onError: (e: Error) => toast.error("Could not start training", { description: e.message }),
  });

  const archive = useMutation({
    mutationFn: (id: number) => api.archiveProfile(id),
    onSuccess: () => {
      toast.success("Product archived", { description: "Its history and models are kept." });
      void qc.invalidateQueries({ queryKey: ["profiles"] });
    },
    onError: (e: Error) => toast.error("Could not archive", { description: e.message }),
  });

  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-4">
        <p className="max-w-[640px] text-caption leading-relaxed text-ink-3">
          Each product carries its own dataset, model, thresholds and evaluation metrics.
          Models are never shared between products: a part can only be judged by the model
          trained for it, and a product with no validated model cannot be inspected at all.
        </p>
        <button
          onClick={() => setAdding(true)}
          className="flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-[7px] border border-line bg-raised px-3.5 text-body font-medium text-ink transition-colors hover:border-brand-dim mouse:min-h-0 mouse:py-1.5"
        >
          <Plus className="size-3.5" strokeWidth={2.4} />
          Add product
        </button>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-2 gap-5 max-xl:grid-cols-1">
          {[0, 1].map((i) => (
            <div key={i} className="h-[420px] animate-pulse rounded-[12px] bg-raised/60" />
          ))}
        </div>
      ) : profiles.length === 0 ? (
        <div className="panel">
          <EmptyState
            icon={Package}
            title="No product profiles"
            body="Add a product to configure its dataset and train a model for it."
          />
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-5 max-xl:grid-cols-1">
          {profiles.map((p) => (
            <ProductCard
              key={p.id}
              p={p}
              training={training}
              isSelected={p.id === selectedId}
              onSelect={() => select(p.id)}
              onTrain={() => train.mutate(p.id)}
              onArchive={() => archive.mutate(p.id)}
            />
          ))}
        </div>
      )}

      {adding && <NewProductDialog onClose={() => setAdding(false)} />}
    </div>
  );
}
