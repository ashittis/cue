export type PipelineType = "A" | "B" | "C";
export type ProjectStatus = "draft" | "processing" | "ready" | "exported" | "error" | "uploaded" | "transcribing" | "transcribed" | "analysing" | "analysed" | "rendering";

// Returned from GET /projects (list) and POST /projects
export interface ProjectSummary {
  id: string;
  name: string;
  pipeline_type: PipelineType;
  status: ProjectStatus;
  thumbnail_url: string | null;
  video_count: number;
}

// Returned from GET /projects/{id}/detail
export interface ProjectDetail {
  id: string;
  name: string;
  pipeline_type: PipelineType;
  status: ProjectStatus;
  thumbnail_url: string | null;
  videos: ProjectVideo[];
}

export interface ProjectVideo {
  id: string;
  project_id: string;
  title: string;
  position: number;
  status: ProjectStatus;
  source_file_path: string | null;
  preview_url: string | null;
  transcript: Transcript | null;
  segments: Segment[] | null;
  render_spec: RenderSpec | null;
  // True once an EDL exists (cinematic content opens in the Timeline NLE after render).
  has_edl?: boolean;
}

export interface Transcript {
  text: string;
  confidence: number;
  words: Word[];
  utterances: Utterance[];
}

export interface Word {
  text: string;
  start: number;
  end: number;
  confidence: number;
  speaker?: string;
}

export interface Utterance {
  speaker: string;
  text: string;
  start: number;
  end: number;
  words: Word[];
}

export interface QCViolation {
  type: string;
  severity: string;
  character: string;
  expected: string;
  observed: string;
  message: string;
}

export interface BrollOpportunity {
  timestamp_start: number;
  timestamp_end: number;
  concept: string;
  suggested_prompt: string;
  generated_url?: string;
  status?: "pending" | "generating" | "ready";
  composed_prompt?: string;
  qc?: { shot_index: number; passed: boolean; violations: QCViolation[] } | null;
}

export interface Segment {
  id: number;
  start: number;
  end: number;
  text: string;
  speaker: string;
  energy?: number;
  semantic_density?: number;
  engagement_score?: number;
  segment_type?: string;
  emotion?: string;
  pacing?: string;
  broll_opportunities?: BrollOpportunity[];
}

export interface RenderSpec {
  platform: string;
  caption_style: string;
  include_music: boolean;
  music_url: string | null;
  voice_url: string | null;
  broll_urls: string[];
  // Pipeline-specific payloads stored on the same JSON column:
  sequence?: { order: number[]; strategy?: string } | null;     // assemble
  storyboard_images?: (string | null)[];                         // generative (A)
  script?: unknown;                                              // generative (A)
  transition_summary?: Record<string, number>;                   // assemble render
  intensity_used?: number;
}

export interface CreateProjectPayload {
  name: string;
  pipeline_type: PipelineType;
  video_count: number;
  archetype?: string;
  source_mode?: string;
}

// ── Pipeline B editor — EDL (edit decision list) ─────────────────────────────
// Mirrors backend/services/edl_builder.py. The editable multi-track timeline:
// linked video(v1)+audio(a1) spine pairs, video-only inserts on v2 (L-cuts), and
// a music lane a2. Times are seconds.
export type TrackType = "video" | "audio";
export type LinkState = "linked" | "unlinked";
export type ItemOrigin = "auto" | "insert" | "user";

export interface EDLSource {
  id: string;
  kind: "clip" | "source_file" | "asset" | "generated";
  url: string | null;
  path: string | null;
  duration: number | null;
  has_audio: boolean;
  label?: string;
  tags?: string | null;
}

export interface EDLTrack {
  id: string;
  type: TrackType;
  index: number;
  label: string;
  muted: boolean;
  solo: boolean;
  locked: boolean;
}

export interface EDLReframe {
  focus_x: number;
  focus_y: number;
}

export interface EDLInsertMeta {
  concept: string | null;
  ken_burns: boolean;
  safe_zone: string;
  source: string | null;
}

// Per-clip colour grade (Phase 3). All optional with neutral defaults so a clip
// without a grade renders identically to before.
export interface EDLColor {
  brightness?: number; // -1..1, ffmpeg eq brightness, default 0
  contrast?: number;   // 0..2, ffmpeg eq contrast, default 1
  saturation?: number; // 0..3, ffmpeg eq saturation, default 1
  preset?: string | null; // named look (warm/cool/mono/punch) layered on top
}

// Per-clip Ken Burns punch-in (Phase 7). Scales from→to over the clip duration.
export interface EDLKenBurns {
  from_scale: number; // e.g. 1.0
  to_scale: number;   // e.g. 1.12
  focus_x?: number;   // 0..1, default 0.5
  focus_y?: number;   // 0..1, default 0.5
}

export interface EDLItem {
  id: string;
  track_id: string;
  source_id: string | null;
  kind: TrackType;
  in_point: number;
  out_point: number;
  timeline_start: number;
  timeline_end: number;
  speed: number;
  link_group_id: string | null;
  link_state: LinkState;
  enabled: boolean;
  label: string;
  reframe: EDLReframe | null;
  origin: ItemOrigin;
  insert_meta: EDLInsertMeta | null;
  // Optional per-clip edit fields (additive; absent ⇒ neutral defaults at render).
  volume?: number;        // audio gain multiplier, default 1 (Phase 2)
  fade_in?: number;       // audio fade-in seconds, default 0 (Phase 2)
  fade_out?: number;      // audio fade-out seconds, default 0 (Phase 2)
  color?: EDLColor | null;       // colour grade (Phase 3)
  ken_burns?: EDLKenBurns | null; // punch-in (Phase 7)
}

export interface EDLTransition {
  id: string;
  track_id: string;
  from_item: string;
  to_item: string;
  type: string;
  xfade: string;
  duration: number;
  on_beat: boolean;
  editable: boolean;
}

export interface EDLCaptionWord {
  text: string;
  start: number;
  end: number;
}

export interface EDLCaption {
  id: string;
  track_index: number;
  text: string;
  timeline_start: number;
  timeline_end: number;
  words: EDLCaptionWord[];
  style: string;
  edited: boolean;
}

export interface EDLMarker {
  id: string;
  time: number;
  label: string;
  color: string;
  kind: "user" | "beat" | "chapter";
}

// An opt-in AI enhancement marker — NOT a timeline item. The user clicks it,
// previews a generated concept, and only on approve does it become a v2 layer.
export type SuggestionStatus = "proposed" | "ready" | "approved" | "rejected";

export interface EDLSuggestion {
  id: string;
  status: SuggestionStatus;
  timeline_start: number;
  timeline_end: number;
  concept: string;
  reason: string; // the "why" surfaced in the panel
  suggested_prompt: string;
  segment_id: number | null;
  opportunity_index: number;
  source: "generate" | "retrieve";
  asset_url: string | null; // set for library (retrieve) matches — pre-previewed
  approved_item_id: string | null; // the v2 item once approved (reject removes it)
}

// A manual text/title overlay (Phase 4) — distinct from word-level `captions`.
// Position is normalized 0..1 (x,y = center) so it's resolution-independent.
export interface EDLTextOverlay {
  id: string;
  text: string;
  timeline_start: number;
  timeline_end: number;
  x: number;
  y: number;
  size: number;   // font size in px at a 1080-wide reference; render scales it
  color: string;  // hex, e.g. "#ffffff"
  bg: boolean;    // semi-transparent box behind the text for legibility
}

export interface EDL {
  version: number;
  revision: number;
  origin: "auto" | "edited";
  auto_signature: string;
  duration: number;
  fps: number;
  frame: number;
  sources: EDLSource[];
  tracks: EDLTrack[];
  items: EDLItem[];
  transitions: EDLTransition[];
  captions: EDLCaption[];
  markers: EDLMarker[];
  suggestions: EDLSuggestion[];
  overlays?: EDLTextOverlay[]; // optional; absent on EDLs built before Phase 4
  meta: Record<string, unknown>;
}

export interface EDLResponse {
  edl: EDL;
  version: number;
  origin: "auto" | "edited";
  proxy_url: string | null;
}

// ── Creative Brief + Archetype (v2 Layer 0) ──────────────────────────────────
export type ArchetypeKey =
  | "direct_ad"
  | "brand_marketing"
  | "educational"
  | "story"
  | "podcast_clip"
  | "testimonial";

export type SourceMode = "generate" | "cinematic" | "mine" | "assemble" | "sequence";

export interface ArchetypeProfile {
  key: string;
  label: string;
  summary: string;
  hook: string;
  structure: string[];
  cta: string;
  cut_rhythm: string;
  default_pacing: string;
  default_intensity: number;
  music_register: string;
  broll_strategy: string;
  caption_density: string;
  duration_range: [number, number];
  style_preset: string;
  intake_fields: string[];
  scoring_weights: Record<string, number>;
}

export interface ArchetypesResponse {
  version: number;
  archetypes: ArchetypeProfile[];
  // Subset of archetype keys offered for Pipeline C's light use-case picker.
  sequence_use_cases?: string[];
}

// ── Pipeline C (Sequence) — discovered clips ─────────────────────────────────
// One candidate short auto-discovered + auto-edited from a long-form source. A
// clip is a child ProjectVideo (id) sharing the source file; open it in the EDL
// studio to tweak. Times are seconds, relative to the SOURCE video.
export interface SequenceClip {
  id: string;
  parent_video_id: string | null;
  title: string;
  hook: string;
  score: number;
  reason: string;
  use_case: string | null;
  start: number;
  end: number;
  duration: number;
  kept: boolean;
  status: ProjectStatus;
  proxy_url: string | null;
  preview_url: string | null;
}

export interface SequenceClipsResponse {
  status: ProjectStatus;
  source_video_id: string;
  clips: SequenceClip[];
}

export interface RepurposeAsset {
  id: string;
  label: string;
  storage_path: string;
  kind: "clip" | "image";
  tags: string | null;
  duration: number | null;
}

export interface CreativeBrief {
  id?: string;
  project_id?: string;
  archetype: string;
  source_mode: string | null;
  intensity: number | null;
  resolved_intensity?: number;
  intent: Record<string, unknown>;
  audience: Record<string, unknown>;
  message: Record<string, unknown>;
  tone: Record<string, unknown>;
  brand: Record<string, unknown>;
  casting: Record<string, unknown>;
  output: Record<string, unknown>;
  intake_fields?: string[];
  archetype_profile?: ArchetypeProfile;
}

// ── Intelligence Calendar — publish scheduling ───────────────────────────────
// Platform keys mirror backend render.PLATFORM_SPECS.
export type SocialPlatform = "instagram_reels" | "tiktok" | "youtube_shorts" | "twitter";
export type PublishStatus = "scheduled" | "publishing" | "published" | "failed" | "canceled";

export interface PublishSchedule {
  id: string;
  video_id: string;
  project_id: string;
  platform: SocialPlatform;
  scheduled_at: string; // ISO 8601
  status: PublishStatus;
  caption: string | null;
  hashtags: string | null;
  published_url: string | null;
  error_message: string | null;
  attempts: number;
  created_at: string;
  updated_at: string;
}

// A rendered video eligible to be scheduled (calendar's unscheduled rail).
export interface PublishableVideo {
  id: string;
  project_id: string;
  title: string | null;
  status: ProjectStatus;
  preview_url: string | null;
}

export interface PublishAnalytics {
  total: number;
  by_status: Record<string, number>;
  by_platform: Record<string, number>;
  upcoming: number;
  success_rate: number | null;
  performance: {
    views: number | null;
    reach: number | null;
    watch_time: number | null;
    completion_rate: number | null;
    ctr: number | null;
  };
}

export interface BibleCharacterPhoto {
  id: string;
  storage_path: string;
  is_primary: boolean;
}

export interface BibleCharacter {
  id: string;
  name: string;
  description: string | null;
  profile: Record<string, unknown> | null;
  photos: BibleCharacterPhoto[];
}

export interface BibleLocation {
  id: string;
  name: string;
  description: string | null;
  environment_desc: string | null;
  photos: { id: string; storage_path: string }[];
}

export interface BibleProp {
  id: string;
  name: string;
  description: string | null;
  storage_path: string | null;
}

export interface ProjectBible {
  id: string;
  project_id: string;
  style_preset: string;
  palette_intent: string | null;
  tone: string | null;
  mood: string | null;
  avoid: string | null;
  characters: BibleCharacter[];
  locations: BibleLocation[];
  props: BibleProp[];
}
