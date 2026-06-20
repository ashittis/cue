import type {
  ArchetypesResponse,
  CreativeBrief,
  RepurposeAsset,
  EDL,
  EDLResponse,
  EDLSuggestion,
} from "@/types/project";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8001";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "Unknown error");
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "POST", body: JSON.stringify(body) }),
  put: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  delete: (path: string) => request<void>(path, { method: "DELETE" }),
};

// ── Creative Brief + Archetypes (v2 Layer 0) ─────────────────────────────────
export async function getArchetypes(): Promise<ArchetypesResponse> {
  return api.get<ArchetypesResponse>("/api/archetypes");
}

export async function getBrief(projectId: string): Promise<CreativeBrief> {
  return api.get<CreativeBrief>(`/api/brief/${projectId}`);
}

export async function updateBrief(
  projectId: string,
  patch: Partial<CreativeBrief>,
): Promise<CreativeBrief> {
  return api.put<CreativeBrief>(`/api/brief/${projectId}`, patch);
}

export async function suggestBriefDefaults(
  projectId: string,
  archetype: string,
  sourceMode?: string | null,
): Promise<CreativeBrief> {
  return api.post<CreativeBrief>(`/api/brief/${projectId}/defaults`, {
    archetype,
    source_mode: sourceMode ?? null,
  });
}

export async function getHealth(): Promise<{ status: string; version: string; db: string }> {
  return api.get("/health");
}

// ── Projects ─────────────────────────────────────────────────────────────────
export async function deleteProject(projectId: string): Promise<void> {
  try {
    await api.delete(`/api/projects/${projectId}`);
  } catch (e) {
    // A 404 means the project is already gone (e.g. deleted in another tab or
    // a stale list entry) — that's the end state we wanted, so treat it as success.
    if (e instanceof Error && e.message.startsWith("404")) return;
    throw e;
  }
}

// ── Pipeline A script flow — resumable draft ─────────────────────────────────
// The studio's script/storyboard working state is persisted server-side so the
// flow can be left and resumed exactly where it was (inputs, edited script,
// reordered beats, generated images, current step).
export interface ScriptDraft {
  idea: string;
  audience: string;
  tone: string;
  duration: number;
  step: number;
  full_script: string;
  storyboard: { beat: string; text: string; visual: string; duration: number }[];
  storyboard_images: (string | null)[];
}

export interface ScriptDraftResponse {
  draft: ScriptDraft | null;
  script: { full_script?: string; storyboard?: ScriptDraft["storyboard"] } | null;
  storyboard_images: (string | null)[];
}

export async function getScriptDraft(videoId: string): Promise<ScriptDraftResponse> {
  return api.get<ScriptDraftResponse>(`/api/script/${videoId}/draft`);
}

export async function saveScriptDraft(videoId: string, draft: ScriptDraft): Promise<{ saved: boolean }> {
  return api.post(`/api/script/${videoId}/draft`, draft);
}

export async function uploadFile(path: string, file: File): Promise<unknown> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}${path}`, { method: "POST", body: form });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

// Multi-file upload (Pipeline B "assemble" — many clips at once)
export async function uploadFiles(path: string, files: File[]): Promise<unknown> {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  const res = await fetch(`${BASE}${path}`, { method: "POST", body: form });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

// ── Repurpose library (the /library page) ────────────────────────────────────
export async function getLibrary(): Promise<RepurposeAsset[]> {
  return api.get<RepurposeAsset[]>("/api/library");
}

export async function uploadLibraryAsset(file: File, label: string, tags: string): Promise<RepurposeAsset> {
  const form = new FormData();
  form.append("file", file);
  form.append("label", label);
  form.append("tags", tags);
  const res = await fetch(`${BASE}/api/library/upload`, { method: "POST", body: form });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<RepurposeAsset>;
}

export async function deleteLibraryAsset(id: string): Promise<void> {
  await api.delete(`/api/library/${id}`);
}

// ── Pipeline B editor — EDL ───────────────────────────────────────────────────
// GET lazily builds the auto EDL on first open. PUT/autosave persist user edits.
// rebuild re-seeds from analysis (force = revert-to-auto). proxy-render kicks off a
// debounced low-res preview (result arrives over the /ws/{video} socket).
export async function getEDL(videoId: string): Promise<EDLResponse> {
  return api.get<EDLResponse>(`/api/edl/${videoId}`);
}

export async function putEDL(videoId: string, edl: EDL): Promise<{ version: number; origin: string }> {
  return api.put(`/api/edl/${videoId}`, { edl });
}

export async function autosaveEDL(videoId: string, edl: EDL): Promise<{ version: number; origin: string }> {
  return api.post(`/api/edl/${videoId}/autosave`, { edl });
}

export async function rebuildEDL(
  videoId: string,
  force = false,
): Promise<{ edl?: EDL; version: number; origin: string; reconciled?: boolean; message?: string }> {
  return api.post(`/api/edl/${videoId}/rebuild?force=${force ? "true" : "false"}`, {});
}

export async function startProxyRender(videoId: string): Promise<{ status: string; version: number }> {
  return api.post(`/api/edl/${videoId}/proxy-render`, {});
}

// ── Suggestions (opt-in AI enhancements) ──────────────────────────────────────
// generateSuggestion reuses the existing b-roll generation (stores the preview on
// segments + broadcasts `broll_ready` over WS). analyse(+selection) (re)place the
// markers. getSuggestions refreshes just the markers after a `suggestions_updated` WS.
export async function generateSuggestion(
  videoId: string,
  segmentIndex: number,
  opportunityIndex: number,
  overridePrompt: string | null = null,
): Promise<{ status: string; prompt: string }> {
  return api.post(`/api/broll/${videoId}/generate`, {
    segment_index: segmentIndex,
    opportunity_index: opportunityIndex,
    override_prompt: overridePrompt,
  });
}

export async function analyseVideo(videoId: string, archetype?: string | null): Promise<{ status: string }> {
  return api.post(`/api/analyse/${videoId}`, { archetype: archetype ?? null });
}

export async function analyseSelection(
  videoId: string,
  start: number,
  end: number,
  archetype?: string | null,
): Promise<{ status: string; range: [number, number] }> {
  return api.post(`/api/analyse/${videoId}/selection`, { start, end, archetype: archetype ?? null });
}

export async function getSuggestions(videoId: string): Promise<{ suggestions: EDLSuggestion[] }> {
  return api.get(`/api/edl/${videoId}/suggestions`);
}

// ── Timeline visual aids (filmstrips + waveforms) ─────────────────────────────
// Both are cached server-side per source; the returned url is /uploads-relative,
// so prefix with mediaUrl() to display. source_id is optional — omit to use the
// video's own uploaded source file.
export interface FilmstripResponse {
  url: string;
  frames: number;
  interval: number;
  height: number;
  duration: number;
}

export interface WaveformResponse {
  peaks: number[];
  duration: number;
}

/** Turn a backend /uploads/... path into an absolute URL the browser can load. */
export function mediaUrl(path: string): string {
  if (!path) return path;
  if (path.startsWith("http")) return path;
  return `${BASE}${path.startsWith("/") ? "" : "/"}${path}`;
}

// ── AI cleanup (silence + filler removal) ─────────────────────────────────────
// Both return timeline ranges (seconds) the editor ripple-cuts via deleteTimeRanges.
export interface SilenceResponse {
  ranges: [number, number][];
  count: number;
  removed_seconds: number;
}

export interface FillerHit {
  start: number;
  end: number;
  word: string;
}

export interface FillerResponse {
  fillers: FillerHit[];
  count: number;
  removed_seconds: number;
}

export async function getSilences(videoId: string, threshold = 0.6): Promise<SilenceResponse> {
  return api.get<SilenceResponse>(`/api/edl/${videoId}/silences?threshold=${threshold}`);
}

export async function getFillers(videoId: string): Promise<FillerResponse> {
  return api.get<FillerResponse>(`/api/edl/${videoId}/fillers`);
}

export async function getThumbnails(videoId: string, sourceId?: string | null): Promise<FilmstripResponse> {
  const q = sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : "";
  return api.get<FilmstripResponse>(`/api/media/${videoId}/thumbnails${q}`);
}

export async function getWaveform(videoId: string, sourceId?: string | null): Promise<WaveformResponse> {
  const q = sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : "";
  return api.get<WaveformResponse>(`/api/media/${videoId}/waveform${q}`);
}
