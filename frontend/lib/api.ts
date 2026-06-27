import type {
  ArchetypesResponse,
  CreativeBrief,
  RepurposeAsset,
  EDL,
  EDLResponse,
  EDLSuggestion,
  PublishSchedule,
  PublishableVideo,
  PublishAnalytics,
  SocialPlatform,
  SequenceClip,
  SequenceClipsResponse,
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
// Cinematic pipeline (Phase 1): the narrative spec expanded from the idea, before
// the script. Stored at render_spec.narrative and carried in the script draft.
export interface NarrativeSpec {
  theme: string;
  genre: string;
  logline: string;
  emotional_arc: string[];
  target_duration: number;
  structure: string;
  tone_keywords: string[];
  archetype?: string;
}

export interface ScriptDraft {
  idea: string;
  audience: string;
  tone: string;
  duration: number;
  step: number;
  full_script: string;
  storyboard: { beat: string; text: string; visual: string; duration: number }[];
  storyboard_images: (string | null)[];
  narrative?: NarrativeSpec | null;
}

export interface ScriptDraftResponse {
  draft: ScriptDraft | null;
  script: { full_script?: string; storyboard?: ScriptDraft["storyboard"] } | null;
  storyboard_images: (string | null)[];
  delivery_mode?: "voiceover" | "dialogue";
  narrative?: NarrativeSpec | null;
  source_mode?: string | null;
}

export async function getScriptDraft(videoId: string): Promise<ScriptDraftResponse> {
  return api.get<ScriptDraftResponse>(`/api/script/${videoId}/draft`);
}

export async function saveScriptDraft(videoId: string, draft: ScriptDraft): Promise<{ saved: boolean }> {
  return api.post(`/api/script/${videoId}/draft`, draft);
}

// Cinematic pipeline: expand the idea into a narrative spec before scripting.
export async function generateNarrative(
  videoId: string,
  body: { idea: string; archetype?: string; target_duration?: number },
): Promise<NarrativeSpec> {
  return api.post<NarrativeSpec>(`/api/script/${videoId}/narrative`, body);
}

// Cinematic pipeline: Scene → Shot tree (Phase 2+).
export interface CinematicShot {
  id: string;
  index: number;
  scene_id: string;
  shot_type: string;
  camera_intent: string;
  framing: string;
  visual: string;
  text: string;
  speaker: string | null;
  visible_characters: string[];
  location: string;
  est_duration: number;
  locked_duration: number | null;
  transition_in: string;
  keyframe_a: string | null;
  keyframe_b: string | null;
  clip_url: string | null;
  has_dialogue: boolean;
  voice_url: string | null;
  needs_review?: boolean;
}

export interface CinematicScene {
  id: string;
  index: number;
  beat: string;
  location: string;
  characters: string[];
  mood: string;
  summary: string;
  shots: CinematicShot[];
}

export interface CinematicPlan {
  version: number;
  timing_status: "estimated" | "audio_generated" | "locked";
  scenes: CinematicScene[];
  shot_plan: unknown[];
}

export async function planScenes(videoId: string, archetype?: string): Promise<CinematicPlan> {
  return api.post<CinematicPlan>(`/api/script/${videoId}/plan-scenes`, { archetype });
}

export async function generateKeyframes(
  videoId: string,
): Promise<{ keyframes: (string | null)[]; needs_review: boolean[] }> {
  return api.post(`/api/script/${videoId}/keyframes`, {});
}

export async function generateShotClips(
  videoId: string,
): Promise<{ status: string; clips: (string | null)[] }> {
  return api.post(`/api/script/${videoId}/shot-clips`, {});
}

export async function lockTiming(
  videoId: string,
  voiceId = "Rachel",
): Promise<{ timing_status: string; duration: number; shot_plan: unknown[] }> {
  return api.post(`/api/script/${videoId}/lock-timing`, { voice_id: voiceId });
}

// ── Pipeline B — clip → storyboard (Gemini watches the selected clip) ─────────
export interface StoryboardBeat {
  beat: string;
  text: string;
  visual: string;
  duration: number;
}

export interface AnalyseClipResponse {
  storyboard: StoryboardBeat[];
  transcript: string;
  full_script: string;
  archetype: string;
}

// Gemini transcribes the selected clip and turns it into an archetype storyboard.
export async function analyseClip(
  videoId: string,
  window?: { start?: number; end?: number; archetype?: string },
): Promise<AnalyseClipResponse> {
  return api.post<AnalyseClipResponse>(`/api/script/${videoId}/analyse-clip`, window ?? {});
}

// Generate one image per storyboard beat (shared with the Pipeline A image step).
export async function generateStoryboardImages(
  videoId: string,
  beats: StoryboardBeat[],
): Promise<{ image_urls: (string | null)[]; needs_review?: boolean[] }> {
  return api.post(`/api/script/${videoId}/storyboard-images`, { beats });
}

// ── Character & Prop Bible — cast review (Pipeline A) ─────────────────────────
export type CastKind = "character" | "location" | "prop";

export interface CastEntity {
  id: string;
  name: string;
  description: string | null;
  profile?: Record<string, unknown> | null;
  source: string | null;
  reference_url: string | null;
}

export interface CastResponse {
  characters: CastEntity[];
  locations: CastEntity[];
  props: CastEntity[];
  added?: { characters: number; locations: number; props: number };
}

export async function extractCast(videoId: string): Promise<CastResponse> {
  return api.post<CastResponse>(`/api/script/${videoId}/extract-cast`, {});
}

export async function getCast(videoId: string): Promise<CastResponse> {
  return api.get<CastResponse>(`/api/script/${videoId}/cast`);
}

export async function generateCastReferences(
  videoId: string,
): Promise<{ status: string; pending: number }> {
  return api.post(`/api/script/${videoId}/cast/generate-references`, {});
}

export async function patchCastEntity(
  videoId: string,
  kind: CastKind,
  entityId: string,
  patch: { name?: string; description?: string },
): Promise<{ ok: boolean }> {
  return api.patch(`/api/script/${videoId}/cast/${kind}/${entityId}`, patch);
}

export async function regenerateCastReference(
  videoId: string,
  kind: CastKind,
  entityId: string,
): Promise<{ reference_url: string; profile: unknown }> {
  return api.post(`/api/script/${videoId}/cast/${kind}/${entityId}/regenerate`, {});
}

// ── Render history (Bible → Generations) ─────────────────────────────────────
export interface RenderGeneration {
  id: string;
  video_id: string;
  platform: string | null;
  caption_style: string | null;
  output_url: string | null;
  status: "ready" | "error";
  error_message: string | null;
  created_at: string | null;
}

export async function getProjectGenerations(projectId: string): Promise<RenderGeneration[]> {
  return api.get<RenderGeneration[]>(`/api/render/project/${projectId}/generations`);
}

// Delete one render generation from the Bible → Generations history.
export async function deleteGeneration(generationId: string): Promise<void> {
  return api.delete(`/api/render/generation/${generationId}`);
}

// ── Intelligence Calendar — publish scheduling ───────────────────────────────
export async function getPublishableVideos(projectId?: string): Promise<PublishableVideo[]> {
  const q = projectId ? `?project_id=${projectId}` : "";
  return api.get<PublishableVideo[]>(`/api/publish/publishable-videos${q}`);
}

export async function listSchedules(params?: {
  projectId?: string;
  from?: string;
  to?: string;
}): Promise<PublishSchedule[]> {
  const qs = new URLSearchParams();
  if (params?.projectId) qs.set("project_id", params.projectId);
  if (params?.from) qs.set("from", params.from);
  if (params?.to) qs.set("to", params.to);
  const q = qs.toString();
  return api.get<PublishSchedule[]>(`/api/publish/schedules${q ? `?${q}` : ""}`);
}

export async function createSchedule(body: {
  video_id: string;
  platform: SocialPlatform;
  scheduled_at: string; // ISO 8601
  caption?: string | null;
  hashtags?: string | null;
}): Promise<PublishSchedule> {
  return api.post<PublishSchedule>("/api/publish/schedule", body);
}

export async function updateSchedule(
  scheduleId: string,
  patch: Partial<Pick<PublishSchedule, "platform" | "scheduled_at" | "caption" | "hashtags">>,
): Promise<PublishSchedule> {
  return api.patch<PublishSchedule>(`/api/publish/schedule/${scheduleId}`, patch);
}

export async function cancelSchedule(scheduleId: string): Promise<PublishSchedule> {
  return api.delete(`/api/publish/schedule/${scheduleId}`) as unknown as Promise<PublishSchedule>;
}

export async function publishNow(scheduleId: string): Promise<PublishSchedule> {
  return api.post<PublishSchedule>(`/api/publish/schedule/${scheduleId}/publish-now`, {});
}

export async function getPublishAnalytics(projectId?: string): Promise<PublishAnalytics> {
  const q = projectId ? `?project_id=${projectId}` : "";
  return api.get<PublishAnalytics>(`/api/publish/analytics${q}`);
}

// ── Settings — connected social accounts ─────────────────────────────────────
export interface SocialAccount {
  platform: SocialPlatform;
  handle: string;
  display_name: string | null;
  status: string;
  connected_at: string;
}

export async function listSocialAccounts(): Promise<SocialAccount[]> {
  return api.get<SocialAccount[]>("/api/accounts/social");
}

export async function connectSocialAccount(
  platform: SocialPlatform,
  body: { handle: string; display_name?: string | null },
): Promise<SocialAccount> {
  return api.put<SocialAccount>(`/api/accounts/social/${platform}`, body);
}

export async function disconnectSocialAccount(platform: SocialPlatform): Promise<void> {
  await api.delete(`/api/accounts/social/${platform}`);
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

// ── Pipeline C (Sequence) — discover + curate clips ──────────────────────────
// startDiscovery kicks off the background job (transcribe → analyse → discover →
// auto-edit each moment). Progress + per-clip results arrive over /ws/{videoId}
// ({type:"progress"}, {type:"clip_ready"}, {type:"discovery_done"}); poll
// getSequenceClips as a fallback. The clip id is a child video — open it in the
// existing EDL studio to tweak.
export async function startDiscovery(
  videoId: string,
  maxClips = 30,
): Promise<{ status: string; video_id: string }> {
  return api.post(`/api/sequence/${videoId}/discover`, { max_clips: maxClips });
}

export async function getSequenceClips(videoId: string): Promise<SequenceClipsResponse> {
  return api.get<SequenceClipsResponse>(`/api/sequence/${videoId}/clips`);
}

export async function setClipKept(clipId: string, kept: boolean): Promise<SequenceClip> {
  return api.patch<SequenceClip>(`/api/sequence/clip/${clipId}`, { kept });
}

export async function deleteSequenceClip(clipId: string): Promise<void> {
  await api.delete(`/api/sequence/clip/${clipId}`);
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
