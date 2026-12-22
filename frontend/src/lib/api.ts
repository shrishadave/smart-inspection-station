import type {
  Distribution, EngineStatus, Inspection, InspectionList, ModelInfo, ProductProfile,
  Summary, TimeSeries, TrainStatus, ArtifactKind,
} from "@/types/api";

/** Appends ?profile_id= when a product is selected. */
function scoped(path: string, profileId?: number | null) {
  if (profileId == null) return path;
  return `${path}${path.includes("?") ? "&" : "?"}profile_id=${profileId}`;
}

const BASE = "/api";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, res.status);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  health: () => request<{ status: string; engine: EngineStatus }>("/health"),
  engine: () => request<EngineStatus>("/engine"),

  // --- products ---
  profiles: (includeArchived = false) =>
    request<ProductProfile[]>(
      `/profiles${includeArchived ? "?include_archived=true" : ""}`,
    ),
  profile: (id: number) => request<ProductProfile>(`/profiles/${id}`),
  createProfile: (body: Record<string, unknown>) =>
    request<ProductProfile>("/profiles", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  updateProfile: (id: number, body: Record<string, unknown>) =>
    request<ProductProfile>(`/profiles/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
  archiveProfile: (id: number) =>
    request<void>(`/profiles/${id}`, { method: "DELETE" }),
  profileModels: (id: number) => request<ModelInfo[]>(`/profiles/${id}/models`),
  activateProfileModel: (id: number, modelId: number) =>
    request<ModelInfo>(`/profiles/${id}/models/${modelId}/activate`, { method: "POST" }),
  trainProfile: (id: number) =>
    request<TrainStatus>(`/profiles/${id}/train`, { method: "POST" }),

  /** Inspection always names the product being inspected. */
  inspect(file: File, profileId: number): Promise<Inspection> {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("profile_id", String(profileId));
    return request<Inspection>("/inspect", { method: "POST", body: fd });
  },

  inspections(params: {
    limit?: number; offset?: number; verdict?: string; min_score?: number;
    profile_id?: number | null;
  } = {}) {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
    });
    const qs = q.toString();
    return request<InspectionList>(`/inspections${qs ? `?${qs}` : ""}`);
  },

  inspection: (id: number) => request<Inspection>(`/inspections/${id}`),
  deleteInspection: (id: number) =>
    request<void>(`/inspections/${id}`, { method: "DELETE" }),

  summary: (profileId?: number | null) =>
    request<Summary>(scoped("/stats/summary", profileId)),
  timeseries: (interval = "hour", profileId?: number | null) =>
    request<TimeSeries>(scoped(`/stats/timeseries?interval=${interval}`, profileId)),
  distribution: (bins = 20, profileId?: number | null) =>
    request<Distribution>(scoped(`/stats/distribution?bins=${bins}`, profileId)),

  models: () => request<ModelInfo[]>("/models"),
  activateModel: (id: number) =>
    request<ModelInfo>(`/models/${id}/activate`, { method: "POST" }),

  trainStatus: () => request<TrainStatus>("/train/status"),
  startTraining: (body: Record<string, unknown> = {}) =>
    request<TrainStatus>("/train", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};

export const artifactUrl = (id: number, kind: ArtifactKind) =>
  `${BASE}/inspections/${id}/image/${kind}`;
