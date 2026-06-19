# Cue — Full Implementation Plan

> Source of truth for the entire build. Check `ui.md` and `idea.md` alongside this document for all design and product decisions.

---

## Confirmed Stack

| # | Decision | Choice | Notes |
|---|---|---|---|
| 1 | Frontend | **Next.js 15 App Router** | Routing, layouts, Vercel deploy |
| 2 | Backend | **Python 3.11 + FastAPI** | AI/ML libs are Python-native |
| 3 | Database | **Supabase (PostgreSQL)** | DB + storage + auth in one |
| 4 | Auth | **Supabase Auth** | Already in stack |
| 5 | Transcription | **AssemblyAI API** | Best accuracy + native diarisation |
| 6 | LLM | **OpenAI GPT-4o** | Semantic analysis, scoring, refine |
| 7 | TTS / Voice clone | **ElevenLabs** | Best quality, 29 languages |
| 8a | Image b-roll | **GPT Image 2** (OpenAI API) | DALL-E 3 retired May 2026 |
| 8b | Video b-roll | **Kling 3.0** (primary) + **Veo** (short clips ≤8s) | Veo max 8s — not primary |
| 9 | Beat detection | **madmom** (primary) + librosa fallback | ±2–5% error, FastAPI-ready |
| 10 | File uploads | **Supabase Storage + TUS** | Native resumable, 50GB limit |
| 11 | Video assembly | **FFmpeg via subprocess** + Celery + Redis | Only viable option for complex edits |
| 12 | AI in v1 | **Hybrid** — real transcription + LLM, stubbed generation initially | Lets UI work first |
| 13 | Target | **Mobile-responsive web** | Desktop-first editor, responsive dashboard |
| 14 | Deploy | **Vercel** (frontend) + **Railway** (backend) | Railway supports Python/Docker |
| 15 | Components | **shadcn/ui** (Radix + Tailwind) | Maps to ui.md colour tokens exactly |
| 16 | Timeline | **Custom-built** (React + SVG + Zustand + Wavesurfer.js) | No library matches the spec |
| 17 | Pipeline first | **Pipeline B** | Harder, more defensible; A reuses B modules |
| 18 | Collaboration | **Team + solo** | Approval workflow in plan from Phase 2 |

---

## Research Findings Summary

### Timeline Libraries
No off-the-shelf library fits. Build custom using: Wavesurfer.js (waveform), Vidstack (playback sync), Zustand (state), React + SVG (timeline rendering), Remotion (server-side render backend).

### Transcription
AssemblyAI wins for production: native word-level timestamps, native speaker diarisation, 14.5% WER (best hosted), 2–5s latency for 10-min files, $0.27–0.40/hr with all features.

### Beat Detection
madmom: ±2–5% error, deep-learning based, actively maintained, 3–8s per 3-min track, GPU-optional. librosa as fallback (±5–15%, simpler install).

### TTS / Voice Cloning
ElevenLabs: 98% natural, 1–3s latency, 29 languages, 30s minimum sample. Cartesia is faster (0.5–1.5s) and cheaper if ElevenLabs cost becomes an issue.

### Image / Video Generation
- **GPT Image 2**: replaces DALL-E 3 (retired May 12, 2026). Token-based pricing ~$0.04–0.35/image. Same OpenAI client. Good photorealism.
- **Veo 3.1**: accessible via Gemini API and Vertex AI (no waitlist). Max 8 seconds per clip. $0.03–0.75/sec. Not suitable as primary b-roll.
- **Kling 3.0**: ~$0.12 per 5s clip, fast, good quality — primary video b-roll.
- **Luma Dream Machine**: $0.95–1.05/clip, premium quality — hero b-roll.

### File Uploads
Supabase Storage supports TUS natively. Use Uppy on frontend for direct upload. Backend creates signed TUS URL, webhook on completion triggers Celery job.

### FFmpeg vs Cloud
Self-hosted FFmpeg via direct subprocess is the only option that handles: karaoke ASS captions + Ken Burns zoompan + sidechain audio ducking + multi-format output in one pass. MediaConvert equivalent: ~$4,500/mo. Self-hosted: ~$75–200/mo.

---

## The Project Bible — Campaign Consistency System

This is the most important addition beyond idea.md. Adapted from the Board21 backend's Nool design system and character consistency mechanisms.

### Problem Being Solved

A jewellery brand creates 10 videos for a campaign. "Priya" (the lead character) must look identical across all 10 videos. The store must look the same. The lighting mood must match. Without a systematic consistency layer, each b-roll generation is independent and the character drifts.

### What the Project Bible Is

A project-level design system that persists across every video in a campaign. Defined once, referenced by every b-roll generation call across all videos.

```
Project
└── Project Bible
    ├── Characters   — named people with reference photos + auto-generated profiles
    ├── Locations    — named places with reference photos + environment descriptions
    ├── Brand Style  — visual style preset, palette, tone, mood
    └── Props        — key props with reference images
```

### How Consistency Is Maintained (adapted from Board21)

**1. Face Authority Pattern**
When a character from the Bible appears in a b-roll segment, their reference photos are injected as multimodal image parts into the GPT Image 2 prompt, labeled with strict extraction instructions:

```
[FACE AUTHORITY — PRIYA — PRIORITY 1 — FACE & HAIR ONLY]
EXTRACT ONLY: face shape, eye shape/colour/spacing, nose, lip shape,
skin tone, skin texture, age markers, hair style/colour/texture.
IGNORE COMPLETELY: clothing, accessories, body structure, background.
Character clothing comes ONLY from the scene description.
```

**2. VISIBLE Tag Scoping**
Each b-roll prompt begins with `[VISIBLE: CharacterName1, CharacterName2]` so only the relevant characters' reference photos are injected — preventing face leakage across characters.

**3. Location Lock**
Location reference photos are injected as `[LOCATION AUTHORITY — StoreName — PRIORITY 2]` with instructions to match architecture, lighting, and spatial layout.

**4. Style Preset Layer**
A named style preset (from 5 options: `low_fi_sketch`, `line_art`, `tonal`, `full_color`, `production_ready`) is injected as the final prompt layer. For video campaigns, `production_ready` is the default.

**5. Vision QC (Post-Generation)**
After every b-roll generation, GPT-4o Vision inspects the result against the Bible's character profiles and flags:
- Age drift (>5 years from profile)
- Forbidden attire violations
- Location/environment mismatches

**6. Campaign Continuity Record**
A `CampaignContinuity` JSON record tracks visual state across all videos in a project: last observed costume per character, location states, prop positions. Video 5 can inherit costume state from Video 3.

### Character Profile Auto-Generation

When a user uploads a reference photo for a character, GPT-4o Vision auto-generates a structured profile:

```json
{
  "gender": "female",
  "apparent_age": "28-32",
  "build": "slender, 5'6\"",
  "hair": "black, straight, shoulder-length",
  "skin_tone": "warm medium brown",
  "distinctive_features": ["mole above left lip", "almond eyes"],
  "default_attire": "contemporary professional, saree or western business",
  "forbidden_attire": ["athletic wear", "casual jeans", "head coverings"]
}
```

This profile drives `[AGE LOCK]`, `[GENDER LOCK]`, and `[ATTIRE CONSTRAINT]` blocks in every generation call that includes this character.

---

## Board21 Code Reuse Map

The Board21 backend at `D:\etc\Prototypes\Board21\backend` contains production-ready implementations of several systems Cue needs. Path is confirmed accessible.

| Board21 File | Cue Target | Change Required |
|---|---|---|
| `services/nool_style_presets.py` | `backend/services/style_presets.py` | **Copy directly** — style blocks are provider-agnostic |
| `services/vision_qc.py` | `backend/services/vision_qc.py` | **Adapt** — swap `processor._call_with_fallback(Gemini)` → `openai.chat.completions.create(GPT-4o Vision)` |
| `services/character_ref_builder.py` | `backend/services/bible_ref_builder.py` | **Adapt** — simplify 3-tier resolution for Bible characters vs scene characters; keep VISIBLE tag + remote-mention logic |
| `models/nool_models.py` (NoolWorld, NoolElement) | `backend/models/project_bible.py` | **Re-architect** — strip graph/node structure, keep World/Character/Location/Prop as flat Pydantic models |
| Face Authority prompt pattern (in `ai_processor.py`) | `backend/services/broll_prompt_composer.py` | **Extract + adapt** — copy the labeled image-part injection pattern, adapt for GPT Image 2 multimodal API |
| `services/nool_prompt_composer.py` (10-layer assembly) | `backend/services/broll_prompt_composer.py` | **Adapt** — simplify to 6 layers relevant to b-roll (World/Character/Location/Style/Negative/Brief) |
| `utils/gemini_retry.py` | `backend/utils/openai_retry.py` | **Re-implement** — same exponential backoff + key pool pattern, for OpenAI rate limit errors |

### Files to Copy First (Phase 5 setup)

```bash
# Copy and adapt these before writing b-roll generation code
cp "D:/etc/Prototypes/Board21/backend/services/nool_style_presets.py" \
   "backend/services/style_presets.py"

cp "D:/etc/Prototypes/Board21/backend/services/vision_qc.py" \
   "backend/services/vision_qc.py"
# Then replace Gemini call with GPT-4o Vision

cp "D:/etc/Prototypes/Board21/backend/services/character_ref_builder.py" \
   "backend/services/bible_ref_builder.py"
# Then simplify for Bible context
```

---

## Project Structure

```
cue/
├── frontend/          ← Next.js App Router — Terminal 1
├── backend/           ← Python FastAPI — Terminal 2
├── README.md          ← Root: how to run both
└── .env.example
```

### Frontend Structure

```
frontend/
├── package.json
├── .env.local
├── next.config.ts
├── tailwind.config.ts       ← All ui.md colour tokens as CSS variables
├── components.json          ← shadcn/ui config
├── public/fonts/            ← Geist + Geist Mono (local)
├── app/
│   ├── layout.tsx           ← Root layout, font injection, global CSS
│   ├── globals.css          ← CSS custom properties from ui.md colour system
│   ├── page.tsx             ← Redirect → /dashboard
│   ├── dashboard/page.tsx   ← Home: pipeline cards + recent projects grid
│   ├── projects/
│   │   ├── page.tsx         ← All projects list
│   │   └── [id]/
│   │       ├── page.tsx     ← Studio router (Pipeline A or B)
│   │       ├── bible/page.tsx ← Project Bible editor
│   │       └── export/page.tsx ← Export & publish
│   ├── pipeline-a/page.tsx  ← Pipeline A entry
│   └── pipeline-b/page.tsx  ← Pipeline B entry
├── components/
│   ├── ui/                  ← shadcn/ui primitives (themed to Cue)
│   ├── layout/
│   │   ├── Sidebar.tsx      ← 220px sidebar, active = blue left border
│   │   ├── TopBar.tsx       ← Search, bell, avatar
│   │   └── AppShell.tsx     ← Sidebar + content wrapper
│   ├── dashboard/
│   │   ├── PipelineCards.tsx    ← Violet A + teal B entry cards
│   │   └── ProjectGrid.tsx      ← Bento grid of recent projects
│   ├── bible/
│   │   ├── BibleLayout.tsx      ← Project Bible 3-tab layout
│   │   ├── CharacterManager.tsx ← Add/edit characters, photo upload, profile viewer
│   │   ├── LocationManager.tsx  ← Add/edit locations with reference photos
│   │   ├── StyleSettings.tsx    ← Style preset picker, palette, tone, mood
│   │   └── PropManager.tsx      ← Key props with reference images
│   ├── studio/
│   │   ├── StudioLayout.tsx     ← Three-panel flex layout
│   │   ├── SourcePanel/
│   │   │   ├── index.tsx        ← Left 280px panel
│   │   │   ├── Waveform.tsx     ← Wavesurfer.js + engagement markers
│   │   │   └── SegmentList.tsx  ← Speaker-labelled segments with scores
│   │   ├── PreviewPanel/
│   │   │   ├── index.tsx        ← Centre flex panel
│   │   │   ├── PhoneFrame.tsx   ← 9:16 phone frame wrapper
│   │   │   ├── VideoPreview.tsx ← Vidstack player
│   │   │   ├── Timeline/
│   │   │   │   ├── index.tsx    ← Multi-track timeline root
│   │   │   │   ├── TrackRow.tsx ← Single track
│   │   │   │   ├── ClipBlock.tsx← Draggable clip rectangle
│   │   │   │   ├── Playhead.tsx ← Blue line + triangle handle
│   │   │   │   ├── CutMarker.tsx← White vertical cut line
│   │   │   │   └── ZoomMarker.tsx← Amber diamond
│   │   │   └── ProcessingLog.tsx← Geist Mono animated AI log
│   │   ├── IntelligencePanel/
│   │   │   ├── index.tsx        ← Right 300px panel
│   │   │   ├── EngagementRing.tsx← Circular progress (teal)
│   │   │   ├── HookDetection.tsx← Hook timestamp pill
│   │   │   ├── ControlToggles.tsx← Silence/filler/b-roll toggles
│   │   │   ├── DurationSlider.tsx← 15/30/60/90s
│   │   │   └── RefinePrompt.tsx ← Expandable text input
│   │   └── BrollConsistencyBadge.tsx ← Shows which Bible character/location used per b-roll
│   ├── export/
│   │   ├── PlatformCards.tsx
│   │   ├── CaptionStylePicker.tsx
│   │   └── PublishSection.tsx
│   └── shared/
│       ├── StatusPill.tsx
│       ├── PipelineBadge.tsx
│       └── MonoText.tsx
├── lib/
│   ├── api.ts               ← Typed fetch wrapper → backend
│   ├── supabase.ts          ← Supabase browser client
│   └── upload.ts            ← TUS upload helper (tus-js-client)
├── store/
│   ├── timeline.ts          ← Zustand: clips, playhead, zoom, selection, undo/redo
│   ├── project.ts           ← Zustand: current project + bible
│   └── processing.ts        ← Zustand: AI job status + log lines
├── hooks/
│   ├── useTimeline.ts
│   ├── useUpload.ts
│   └── useProcessingSocket.ts ← WebSocket → processing log
└── types/
    ├── project.ts
    ├── bible.ts             ← Character, Location, Prop, BrandStyle types
    ├── timeline.ts
    └── api.ts
```

**Frontend env vars:**
```
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
```

**Frontend dependencies:**
```json
{
  "next": "15.x",
  "react": "19.x",
  "typescript": "5.x",
  "tailwindcss": "4.x",
  "wavesurfer.js": "7.x",
  "@vidstack/react": "1.x",
  "zustand": "5.x",
  "tus-js-client": "4.x",
  "geist": "1.x",
  "@supabase/supabase-js": "2.x",
  "@uppy/core": "4.x",
  "@uppy/tus": "4.x",
  "@uppy/dashboard": "4.x"
}
```

---

### Backend Structure

```
backend/
├── requirements.txt
├── .env
├── Dockerfile
├── celeryconfig.py              ← Celery: Redis broker + backend
├── main.py                      ← FastAPI app, router mounts, CORS
├── api/
│   ├── health.py                ← GET /health
│   ├── projects.py              ← CRUD for projects + campaign settings
│   ├── bible.py                 ← Project Bible CRUD (characters, locations, props, style)
│   ├── upload.py                ← Request TUS session + upload-complete webhook
│   ├── transcribe.py            ← POST /transcribe → AssemblyAI job
│   ├── analyse.py               ← POST /analyse → GPT-4o semantic + engagement scoring
│   ├── render.py                ← POST /render → Celery render job
│   ├── broll.py                 ← POST /broll → GPT Image 2 / Kling with Bible injection
│   ├── voice.py                 ← POST /voice → ElevenLabs TTS / clone
│   ├── beats.py                 ← POST /beats → madmom beat detection
│   └── ws.py                    ← WebSocket /ws/{project_id} — real-time job updates
├── workers/
│   ├── transcription.py         ← Celery: AssemblyAI polling loop
│   ├── analysis.py              ← Celery: GPT-4o semantic segmentation + scoring
│   ├── render.py                ← Celery: FFmpeg assembly pipeline
│   ├── broll.py                 ← Celery: b-roll generation with Bible context + Vision QC
│   └── beats.py                 ← Celery: madmom beat detection
├── services/
│   ├── assemblyai.py            ← AssemblyAI client wrapper
│   ├── openai_client.py         ← GPT-4o + GPT Image 2 wrappers
│   ├── elevenlabs.py            ← ElevenLabs TTS + clone
│   ├── kling.py                 ← Kling 3.0 video generation
│   ├── veo.py                   ← Google Veo (≤8s clips only)
│   ├── supabase_client.py       ← Supabase storage + DB client
│   ├── ffmpeg.py                ← FFmpeg subprocess helpers
│   ├── beats.py                 ← madmom + librosa wrappers
│   ├── style_presets.py         ← COPIED from Board21 nool_style_presets.py
│   ├── vision_qc.py             ← ADAPTED from Board21 — Gemini → GPT-4o Vision
│   ├── bible_ref_builder.py     ← ADAPTED from Board21 character_ref_builder.py
│   ├── broll_prompt_composer.py ← ADAPTED from Board21 nool_prompt_composer.py (6-layer)
│   ├── character_profile.py     ← Generate structured character profile from reference photo
│   ├── campaign_continuity.py   ← Track visual state across videos in a project
│   └── project_bible.py         ← Bible CRUD service layer
├── models/
│   ├── project.py               ← Pydantic models for projects
│   ├── project_bible.py         ← ADAPTED from Board21 nool_models.py (NoolWorld → ProjectBible)
│   ├── transcript.py
│   ├── segment.py
│   └── render_spec.py           ← Timeline JSON → render instructions
├── utils/
│   ├── openai_retry.py          ← ADAPTED from Board21 gemini_retry.py (exponential backoff + pool)
│   └── file_helpers.py
└── db/
    ├── schema.sql               ← All Supabase table definitions
    └── queries.py               ← Typed Supabase query helpers
```

**Backend env vars:**
```
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
OPENAI_API_KEY=
ASSEMBLYAI_API_KEY=
ELEVENLABS_API_KEY=
KLING_API_KEY=
GOOGLE_CLOUD_PROJECT=
GOOGLE_APPLICATION_CREDENTIALS=
REDIS_URL=redis://localhost:6379
FRONTEND_URL=http://localhost:3000
```

**Backend dependencies (`requirements.txt`):**
```
fastapi==0.115.x
uvicorn[standard]==0.32.x
celery==5.4.x
redis==5.1.x
supabase==2.x
openai==1.x               # GPT-4o + GPT Image 2 + Vision QC
assemblyai==0.30.x
elevenlabs==1.x
google-cloud-aiplatform==1.x   # Veo
google-genai==0.8.x            # Veo via Gemini API
madmom==0.16.x
librosa==0.10.x                # fallback beat detection
pydantic==2.x
python-multipart==0.0.x
websockets==13.x
httpx==0.27.x
python-dotenv==1.x
aiofiles==24.x
```

---

## Database Schema

```sql
-- Core
CREATE TABLE projects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES auth.users,
  name TEXT NOT NULL,
  pipeline_type TEXT CHECK (pipeline_type IN ('A', 'B')),
  status TEXT DEFAULT 'draft',
  thumbnail_url TEXT,
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- Project Bible
CREATE TABLE project_bibles (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects ON DELETE CASCADE UNIQUE,
  style_preset TEXT DEFAULT 'production_ready',
  palette_intent TEXT,
  tone TEXT,
  mood TEXT,
  avoid TEXT,
  updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE bible_characters (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects ON DELETE CASCADE,
  name TEXT NOT NULL,
  description TEXT,
  profile JSONB,        -- auto-generated: age, build, hair, skin_tone, forbidden_attire[]
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE bible_character_photos (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  character_id UUID REFERENCES bible_characters ON DELETE CASCADE,
  storage_path TEXT NOT NULL,
  is_primary BOOLEAN DEFAULT false,
  uploaded_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE bible_locations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects ON DELETE CASCADE,
  name TEXT NOT NULL,
  description TEXT,
  environment_desc TEXT,   -- auto-generated from reference photo
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE bible_location_photos (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  location_id UUID REFERENCES bible_locations ON DELETE CASCADE,
  storage_path TEXT NOT NULL,
  uploaded_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE bible_props (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects ON DELETE CASCADE,
  name TEXT NOT NULL,
  description TEXT,
  storage_path TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- Video content
CREATE TABLE project_videos (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects ON DELETE CASCADE,
  title TEXT,
  position INTEGER DEFAULT 0,   -- ordering within campaign (Video 1, 2, 3...)
  status TEXT DEFAULT 'draft',
  source_file_path TEXT,
  preview_url TEXT,
  transcript JSONB,
  segments JSONB,
  render_spec JSONB,
  continuity_state JSONB,       -- CampaignContinuity snapshot after this video
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- Jobs
CREATE TABLE generation_jobs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects,
  video_id UUID REFERENCES project_videos,
  type TEXT,     -- transcription | analysis | render | broll | voice | beats
  status TEXT DEFAULT 'pending',
  result JSONB,
  error TEXT,
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- Collaboration
CREATE TABLE project_members (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id UUID REFERENCES projects ON DELETE CASCADE,
  user_id UUID REFERENCES auth.users,
  role TEXT CHECK (role IN ('owner', 'editor', 'reviewer', 'publisher')),
  invited_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE video_comments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  video_id UUID REFERENCES project_videos ON DELETE CASCADE,
  user_id UUID REFERENCES auth.users,
  timecode_ms INTEGER,
  body TEXT NOT NULL,
  resolved BOOLEAN DEFAULT false,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- Creator memory (Phase 10)
CREATE TABLE creator_memory (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES auth.users UNIQUE,
  style_profile JSONB,   -- learned: hook style, caption style, duration preference, b-roll type
  updated_at TIMESTAMPTZ DEFAULT now()
);
```

---

## B-roll Prompt Composition (6-Layer System)

Adapted from Board21's 10-layer nool_prompt_composer. Applied to every b-roll generation call in Cue.

```
Layer 1: [WORLD / CAMPAIGN CONTEXT]
  Brand identity, tone, visual style preset (from ProjectBible.brand_style)
  "Premium jewellery brand. Warm gold palette. Aspirational but intimate. Mumbai setting."

Layer 2: [CHARACTER AUTHORITY — {Name} — PRIORITY 1 — FACE & HAIR ONLY]
  Reference photos injected as image parts. One block per visible character.
  Face + hair extraction only. Clothing comes from Layer 5.

Layer 3: [LOCATION REFERENCE — {Name} — PRIORITY 2]
  Reference photos for the location. Architecture, lighting, materials.

Layer 4: [SCENE BRIEF]
  The semantic content: what is being said, topic keywords, emotional tone.
  Derived from the transcript segment's semantic tags.
  "Speaker explains that the necklace was designed for her grandmother's wedding."

Layer 5: [VISUAL DECISION]
  What to show and how. Derived from AI visual decision engine.
  "CU of hands clasping the necklace. Warm window light. Shallow depth of field."

Layer 6: [NEGATIVE CONSTRAINTS]
  ProjectBible.avoid + per-generation avoid list.
  "[DO NOT include: modern office, fluorescent lighting, fast food, casual streetwear]"

Final:
  [STYLE — PRODUCTION READY]
  Verbatim style block from style_presets.py
```

---

## Implementation Phases

---

### Phase 1 — Project Scaffold + Design System

**Goal:** Both frontend and backend running, talking to each other, colour system implemented exactly per ui.md.

**Frontend:**
- Next.js + Tailwind 4 with CSS custom properties for every colour token from ui.md:
  ```css
  --bg-base: #0A0A0F;
  --surface: #111118;
  --elevated: #1A1A24;
  --border-subtle: #1E1E2E;
  --border-strong: #2E2E44;
  --text-muted: #6B6B8A;
  --text-body: #B0B0CC;
  --text-primary: #EEEEF5;
  --accent-blue: #4D7CFE;
  --accent-violet: #7B5CF0;
  --accent-teal: #00D4A8;
  --accent-amber: #F5A524;
  --destructive: #E5484D;
  ```
- Geist + Geist Mono loaded via `next/font/local`
- AppShell: fixed 220px sidebar, top bar
- Sidebar nav: Home, Projects, Library, Analytics, Settings
- Active nav item: `border-l-2 border-[#4D7CFE] bg-[#1A1A24]`
- All shadcn/ui primitives installed and overridden with Cue tokens
- All routes scaffolded (empty shells)
- `lib/api.ts` typed fetch wrapper pointing at `NEXT_PUBLIC_API_URL`

**Backend:**
- FastAPI app with CORS for frontend origin
- `GET /health` → `{"status": "ok", "version": "0.1.0"}`
- Supabase client init
- Celery + Redis configured (tasks not yet registered)
- `schema.sql` applied to Supabase

**Test:** `npm run dev` → dark shell at `localhost:3000`. `uvicorn main:app` → `localhost:8000/health`. Frontend health widget shows "connected" in teal.

---

### Phase 2 — Dashboard + Project Management

**Goal:** Full home screen, project CRUD, team collaboration model set up.

**Frontend:**
- `PipelineCards.tsx`: violet-bordered Pipeline A + teal-bordered Pipeline B, side by side full-width
- `ProjectGrid.tsx`: 4-column bento grid, thumbnail area, project name, platform badges (IG/YT/TT pills), status pill, mono timestamp
- Pipeline B click → `/pipeline-b` → upload entry
- Pipeline A click → `/pipeline-a` → "coming soon" state
- Empty state: large centred prompt to create first project
- Project settings: name, platform targets, campaign size (number of videos — sets up multi-video structure)

**Backend:**
- `GET /projects` — list user's projects
- `POST /projects` — create project (name, pipeline_type, video_count)
  - Creates `project_bibles` row automatically
  - Creates N `project_videos` rows (one per video in campaign)
- `GET /projects/{id}` — project + videos + bible summary
- `DELETE /projects/{id}`

**Test:** Create a 10-video jewellery campaign project → appears in dashboard grid with 10 video slots.

---

### Phase 3 — Project Bible UI

**Goal:** Users define their characters, locations, style, and props before creating any videos.

**Frontend — `/projects/[id]/bible`:**
- Three-tab layout: Characters | Locations | Style
- **Characters tab:**
  - Add character modal: name, description, upload reference photos (multiple)
  - On photo upload → calls `POST /bible/{project_id}/characters/{id}/generate-profile`
  - Profile viewer: displays auto-generated profile (age, build, hair, skin tone, distinctive features, forbidden attire)
  - Character cards: avatar from primary photo, name, brief profile summary
  - Forbidden attire chips (editable)
- **Locations tab:**
  - Add location modal: name, description, upload reference photos
  - On upload → `POST /bible/{project_id}/locations/{id}/generate-description`
  - Environment description displayed as mono text
- **Style tab:**
  - Style preset picker: 5 cards (Low-fi Sketch / Line Art / Tonal / Full Color / Production Ready) — default: Production Ready
  - Palette intent: text field ("warm gold tones, black marble, soft bokeh")
  - Tone: dropdown (aspirational / intimate / energetic / serene / bold)
  - Mood: free text
  - Avoid: free text ("neon, grunge, overcrowded scenes")
- **Props tab:**
  - Add prop: name, description, optional photo upload

**Backend:**
- `GET/PUT /api/bible/{project_id}` — brand style settings
- `GET/POST /api/bible/{project_id}/characters` — list + create characters
- `PATCH/DELETE /api/bible/{project_id}/characters/{id}`
- `POST /api/bible/{project_id}/characters/{id}/photos` — upload reference photo to Supabase Storage
- `POST /api/bible/{project_id}/characters/{id}/generate-profile` — GPT-4o Vision analyses photo, returns structured profile JSON
- `GET/POST/PATCH/DELETE /api/bible/{project_id}/locations` + photos + generate-description
- `GET/POST/PATCH/DELETE /api/bible/{project_id}/props`

**Key service — `character_profile.py`:**
```python
async def generate_character_profile(photo_url: str, client: OpenAI) -> dict:
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": photo_url}},
                {"type": "text", "text": PROFILE_EXTRACTION_PROMPT}
            ]
        }],
        response_format={"type": "json_object"}
    )
    return json.loads(response.choices[0].message.content)
```

**Test:** Upload a photo for character "Priya" → profile auto-generates with age, hair, skin tone, forbidden attire → save → visible in Bible.

---

### Phase 4 — Pipeline B Upload + Transcription

**Goal:** Upload a video file; transcript appears in left panel with speaker labels.

**Frontend:**
- Upload UI on `/pipeline-b` or within video slot in project: Uppy drag-drop zone, TUS progress with pause/resume, ETA display
- `useUpload.ts`: calls `POST /api/upload/request-session` → gets TUS URL → uploads directly to Supabase → webhooks `POST /api/upload/{id}/complete`
- `ProcessingLog.tsx`: WebSocket `/ws/{project_id}` streams log lines in Geist Mono
- `SegmentList.tsx`: renders speaker-labelled segments with start–end timecodes in mono
- `Waveform.tsx`: Wavesurfer.js renders audio waveform

**Backend:**
- `POST /api/upload/request-session` → creates Supabase TUS signed URL, stores upload record, returns session
- `POST /api/upload/{id}/complete` → enqueues `transcription` Celery task
- `workers/transcription.py`:
  1. Downloads from Supabase Storage
  2. Submits to AssemblyAI with `word_boost`, `speaker_labels=True`, `language_detection=True`
  3. Polls AssemblyAI until complete (SSE-like progress via WebSocket)
  4. Stores word-level transcript + speaker diarisation in `project_videos.transcript`
  5. WebSocket broadcasts completion

**Test:** Upload 10-min podcast → transcript visible in left panel within ~30s, speaker labels correct.

---

### Phase 5 — Intelligence Layers (Analysis + Scoring)

**Goal:** Waveform lights up with engagement heatmap, right panel shows score ring and hook.

**Backend — `workers/analysis.py` Celery task (runs after transcription):**

Step 1 — Semantic segmentation via GPT-4o:
```python
SEGMENTATION_PROMPT = """
Segment this transcript into coherent topic chunks.
For each chunk return: start_ms, end_ms, topic_tag (story|stat|joke|lesson|transition|cta),
emotional_tone, entity_labels[], key_sentence (the most quotable line).
"""
```

Step 2 — Engagement scoring per segment:
- RMS audio energy (librosa) — amplitude average
- Speech rate (words per minute from timestamps)
- Filler word density (count of "um", "uh", "you know", "like" / total words)
- Silence gap count
- Topic novelty (cosine distance from previous segment embedding via OpenAI embeddings)
- Combined into 0–100 score

Step 3 — Hook detection: highest-scoring segment in first 20% of content

Step 4 — Filler word flagging with timestamps

Step 5 — Cut point detection: breath pauses, sentence endings, silence gaps >500ms

Results stored in `project_videos.segments` JSONB.

**Frontend:**
- Waveform updates with coloured overlays: teal = high score, amber = medium, grey = low
- `EngagementRing.tsx`: overall score ring in teal
- `HookDetection.tsx`: hook timestamp pill with bookmark icon
- `ControlToggles.tsx`: silence removal, filler cut, b-roll auto-insert toggles
- `DurationSlider.tsx`: 15 / 30 / 60 / 90s target

**Test:** Analysis completes → waveform heatmap visible → right panel shows engagement score.

---

### Phase 6 — B-roll Generation with Bible Consistency

**Goal:** B-roll images/clips generated for each segment, Bible characters and locations applied consistently, Vision QC validates each result.

**Backend — `workers/broll.py`:**

1. For each selected segment, identify visual decision:
   - Load segment's topic tag, key sentence, entity labels
   - Check if any Bible characters are mentioned (`[VISIBLE: Priya]` if yes)
   - Check if any Bible locations are mentioned

2. Build prompt using `broll_prompt_composer.py` (6-layer system):
   - Layer 1: Brand style from ProjectBible
   - Layer 2: Character Face Authority blocks (reference photos as image parts)
   - Layer 3: Location reference photos
   - Layer 4: Scene brief from transcript segment
   - Layer 5: Visual decision (what to show)
   - Layer 6: Negative constraints from Bible.avoid

3. Call GPT Image 2 for still b-roll, Kling 3.0 for motion b-roll

4. Post-generation: call `vision_qc.py` (adapted from Board21):
   - Send generated image to GPT-4o Vision
   - Check: age matches Bible profile (±5 years), no forbidden attire, location matches environment
   - If critical violation: flag for regeneration
   - If warning: emit `qc_warning` WebSocket event to frontend

5. Update `CampaignContinuity` record with observed costume state

**Key service — `vision_qc.py` (adapted from Board21):**
```python
async def validate_broll(image_url: str, character_profiles: dict, client: OpenAI) -> QCResult:
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": image_url}},
                {"type": "text", "text": build_qc_prompt(character_profiles)}
            ]
        }],
        response_format={"type": "json_object"}
    )
    # Parse violations: age_drift | forbidden_attire | location_mismatch
```

**Frontend:**
- B-roll blocks appear on timeline b-roll track (violet)
- `BrollConsistencyBadge.tsx`: each b-roll block shows which Bible character/location was used
- QC warning: amber border on b-roll block + warning tooltip
- Hover b-roll block → shows generated image thumbnail
- Click → regenerate or replace from upload

**Cross-video consistency:** When working on Video 3 of a campaign, `CampaignContinuity` loaded from Video 2's final state — costume/location descriptions injected as additional context in Layer 4.

**Test:** Upload jewellery brand ad with "Priya" as character → b-roll shows consistent face across segments → QC warnings appear for any violations.

---

### Phase 7 — Assembly + Preview

**Goal:** FFmpeg assembles the edit, preview plays in phone frame, timeline is fully interactive.

**Backend — `workers/render.py`:**

Builds `render_spec.json` then executes FFmpeg pipeline via direct subprocess:

```python
import subprocess

def run_ffmpeg(cmd: list[str], timeout: int = 3600) -> dict:
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True,
            timeout=timeout, check=True
        )
        return {"success": True}
    except subprocess.CalledProcessError as e:
        return {"error": e.stderr}
```

Pipeline steps:
1. Extract + trim segments (`-c copy` for lossless segment extraction)
2. Concatenate with concat demuxer
3. Overlay b-roll with Ken Burns: `zoompan=z='zoom+0.002':x=iw/2-(iw/zoom/2):...`
4. Apply punch-in zoom at emphasis points
5. Silence removal between selected segments
6. Export 720p preview (fast, for studio preview only)

**Frontend — Timeline (custom-built):**
- `Timeline/index.tsx`: SVG-based multi-track timeline
  - `#0D0D14` background
  - Track headers left in muted mono text
  - `TrackRow`: video (teal clips), b-roll (violet blocks), captions (blue), music (dark)
  - `ClipBlock`: rounded rect, selected = `stroke: #4D7CFE`, `box-shadow: inset 0 0 0 1px #4D7CFE22`
  - `CutMarker`: 1px white vertical line with drag handle
  - `ZoomMarker`: amber diamond at emphasis points
  - `Playhead`: blue vertical line with triangle handle, synced with Vidstack player

Zustand timeline state:
```typescript
interface TimelineState {
  clips: Clip[]
  playheadMs: number
  zoomLevel: number
  selectedClipId: string | null
  cutMarkers: number[]
  undoStack: TimelineState[]
}
```

**Storyboard mode** (easy win, 3–5 days):
- FFmpeg extracts 1 thumbnail per 5 seconds during processing
- Grid view below timeline: click frame → seek playhead
- Reorder clips via drag (react-beautiful-dnd)

**Test:** Full interactive editor. Video plays in phone frame. Timeline scrubbing works. B-roll visible on track. Storyboard grid clickable.

---

### Phase 8 — Captions, Music, Voice

**Goal:** Animated captions, auto-ducked background music, TTS voice-over.

**Backend:**

Captions:
- Word-level transcript → ASS subtitle file with karaoke timing (`\k` tags)
- 4 styles: Karaoke (amber sweep), Pop-on (white word-at-a-time), Cinematic (fade at bottom), Minimal (small white)
- FFmpeg burns captions: `ffmpeg -i video.mp4 -vf "ass=captions.ass" output.mp4`

Music:
- Curated royalty-free folder, tagged by mood: energetic / emotional / calm / tense
- GPT-4o maps content's dominant emotional tone → mood tag → selects track
- madmom detects BPM + beat timestamps from selected track
- Cut points snap to nearest beat within 200ms

Audio ducking:
```bash
ffmpeg -i video.mp4 -i music.mp3 \
  -filter_complex "[1]sidechaincompress=threshold=0.001:ratio=5:attack=5:release=50[m];
                   [0:a][m]amix=inputs=2:duration=longest[audio]" \
  -map 0:v -map "[audio]" output.mp4
```

Voice TTS:
- `POST /api/voice/generate` → ElevenLabs TTS → audio file
- `POST /api/voice/clone` → ElevenLabs voice clone from uploaded 30s sample → returns voice_id

**Frontend:**
- `CaptionStylePicker.tsx`: 4 style thumbnail previews in right panel
- Caption track on timeline shows caption blocks
- Re-selecting style → triggers re-render with new ASS style

**Test:** Re-render with Karaoke style → amber highlight sweeps across words in phone preview. Music plays, ducks under speech.

---

### Phase 9 — Export + Publish

**Goal:** Multi-format export, platform-specific formatting, direct publish.

**Backend — `POST /api/render/export`:**

Full-quality FFmpeg render, three formats in one pass:
```bash
ffmpeg -i master.mp4 \
  -vf "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2" \
  -c:v libx264 -preset fast -crf 18 vertical_1080x1920.mp4 \
  -vf "scale=1080:1080:..." square_1080x1080.mp4 \
  -vf "scale=1920:1080:..." horizontal_1920x1080.mp4
```

Per-platform adjustments:
- IG Reels: 9:16, captions in lower third, safe zone padding
- YouTube Shorts: 9:16, strong ending (completion rate signal)
- TikTok: 9:16, raw-feeling aesthetic (reduce post-processing sharpening)

Publish routes (stub → real in v1.5):
- `POST /api/publish/instagram` — Meta API OAuth
- `POST /api/publish/youtube` — YouTube Data API v3
- `POST /api/publish/tiktok` — TikTok Content Posting API

**Frontend — `/projects/[id]/export`:**
- `PlatformCards.tsx`: IG / YT / TT format cards, toggleable, active = blue border
- Quality: 1080p / 4K, 24/30/60fps selectors
- Caption burn toggle, watermark toggle
- `PublishSection.tsx`: connect account cards + schedule date/time picker
- Large "Export & publish" CTA → export job queued → estimated render time in Geist Mono

**Test:** Export → three MP4 files available for download.

---

### Phase 10 — Pipeline A (Text to Video)

**Goal:** Script generation from prompt, full text-to-video assembly reusing all Phase 5–9 modules.

**Flow:**
1. User enters prompt or pastes script on `/pipeline-a`
2. GPT-4o generates structured script: hook + 3 body segments + CTA with selected tone
3. Hook variant generation: 3 alternative openings displayed (pick one)
4. ElevenLabs TTS generates voice-over (or cloned voice)
5. madmom beats detected on selected music
6. For each segment: GPT Image 2 + Kling 3.0 generate visuals (same b-roll pipeline as Phase 6)
7. If Bible is configured, characters and locations are injected — consistent across the entire script
8. FFmpeg assembly (Phase 7–8 pipeline)
9. Preview + export (Phase 9)

**New components:**
- `pipeline-a/page.tsx`: prompt input, tone selector (educational/comedic/emotional/sales), hook variant picker
- Script editor left panel (replaces Waveform panel for Pipeline A)

**Everything else reuses Phase 6–9 modules exactly.**

**Test:** Type "Create a 30-second ad for a handmade jewellery brand featuring Priya from the Bible" → script generated → consistent Priya face across all visuals → preview ready.

---

### Phase 11 — Analytics + Creator Memory

**Goal:** Platform analytics connected, Cue learns creator style, feedback loop.

**Backend:**
- `GET /api/analytics/{video_id}`: fetch watch time, drop-off curve from connected platform APIs
- After each published video: store style profile update in `creator_memory`
  - Hook structure used, caption style, b-roll type, music mood, video length, platform
- `GET /api/memory/{user_id}`: returns style profile
- Creator memory injected into GPT-4o prompts for new projects

**Frontend:**
- Analytics screen: per-video watch time curve, drop-off heatmap, engagement rate
- Insights in studio right panel: "Your 30s videos outperform 60s by 40% on IG"
- A/B hook testing: generate two openings, post both, track winner

---

## Additional Features Verdicts

| Feature | Verdict | Notes |
|---|---|---|
| Real-time collaboration | **Medium — v1.5** | Liveblocks or Yjs. 2–3 weeks. Team use case is in scope so prioritise for v1.5. |
| Mobile app | **Skip v1** | PWA read-only companion in v2. 3-panel editor doesn't translate to touch. |
| Trend intelligence | **Hard — skip v1** | No official TikTok/IG trending audio API. Licensing from Epidemic Sound is $500–2k/mo. |
| Invisible watermarking | **Medium — v2** | Visible = trivial FFmpeg overlay. Imperceptible (DCT/DWT) = commercial API or 4 weeks. |
| Multilingual dubbing | **Medium — v2** | ElevenLabs Dubbing API: 1–2 weeks integration. $1–5/project. Natural v2 feature. |
| Storyboard mode | **Easy — Phase 7** | FFmpeg thumbnails + grid. 3–5 days. Already included in Phase 7. |
| Campaign b-roll consistency | **In plan** | Board21 patterns adapted. Core differentiator for agency use case. |

---

## Run Commands (Root README)

```bash
# Prerequisites
# - Node.js 20+, Python 3.11+, Redis, FFmpeg on PATH

# Terminal 1 — Backend API
cd backend
cp .env.example .env        # fill in API keys
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Terminal 2 — Celery Worker
cd backend
celery -A celeryconfig worker --loglevel=info --concurrency=4

# Terminal 3 — Frontend
cd frontend
cp .env.local.example .env.local   # fill in keys
npm install
npm run dev                # → http://localhost:3000

# Redis (if not running)
redis-server
```

---

## Build Order

```
Phase 1  → Scaffold + design system (both runnable, talking)
Phase 2  → Dashboard + project management
Phase 3  → Project Bible UI (characters, locations, style)
Phase 4  → Pipeline B upload + transcription
Phase 5  → Intelligence layers (semantic + engagement scoring)
Phase 6  → B-roll generation with Bible consistency + Vision QC
Phase 7  → Assembly + interactive timeline + storyboard mode
Phase 8  → Captions + music + voice
Phase 9  → Export + publish (3 formats)
Phase 10 → Pipeline A (text-to-video, reuses Phases 6–9)
Phase 11 → Analytics + creator memory
```

Do not start Phase N+1 until Phase N is fully working and manually tested.

---

## Design Rules (Non-negotiable)

- Every colour must use the exact hex values from `ui.md`. No approximations.
- Teal `#00D4A8` = Pipeline B everywhere. Violet `#7B5CF0` = Pipeline A everywhere.
- Electric blue `#4D7CFE` = primary CTA, active states, Cue brand.
- No drop shadows. No decorative gradients. Thin 1px borders only.
- Geist Mono for all timestamps, timecodes, scores, processing logs.
- The processing log aesthetic (Vercel deployment log applied to AI) is a core product moment — never skip it.
- The Project Bible is the consistency layer — it must be accessible from every video in a campaign, not buried.
