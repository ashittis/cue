export type PipelineType = "A" | "B";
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
}

export interface CreateProjectPayload {
  name: string;
  pipeline_type: PipelineType;
  video_count: number;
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
