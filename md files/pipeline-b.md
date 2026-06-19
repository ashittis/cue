# Pipeline B — Footage Intelligence (complete reference)

Cue's **upload-to-reel** engine. You give it footage you already have; it decides
**what to keep, in what order, and how to cut it** — driven entirely by the Creative
Brief, so the same footage becomes a podcast clip, a hype reel, or an ad depending
on the archetype.

The auto-edit is no longer a one-shot black box. It is now the **starting point of an
editable, multi-track NLE timeline** (an EDL — edit decision list): the user sees,
scrubs, trims, razors, re-orders, and adjusts the cut, with **independent audio and
video** so an AI cutaway can ride over continuous dialogue (an L-cut) without chopping
the audio — then exports. See §3.5.

This document covers Pipeline B alone: the concept, the full processing chain, the
**EDL editor layer**, how the brief configures it, the architecture (services, APIs,
data model), the implementation constraints, and how to verify it.

---

## 1. The problem it solves

Pipeline B is **not** "one long file → one clip." The v2 insight is that it must
handle **any footage you give it** and that two different input shapes converge on
one engine. A generic pipeline treats an ad like a podcast clip; Pipeline B reads
the brief and changes what "best" and "what order" mean per job.

---

## 2. Two input shapes, one engine

| Shape | You upload | Cue does |
|---|---|---|
| **Mine** | One long file (podcast, interview, lecture, vlog) | Segments it on the timeline; finds the strongest self-contained moments |
| **Assemble** | Many separate clips (raw takes, event footage, b-roll dump, multiple angles) | Scores each clip against the others, selects keepers, orders them into a coherent sequence, stitches with transitions |

Both produce the same intermediate object — a **pool of scored candidate
segments**. Everything downstream operates on that pool, so the two shapes share
one pipeline.

- A long file is **segmented** into candidates (mine).
- A batch of clips — each clip **is** a candidate (assemble).

**Code:** `backend/services/candidate_pool.py`
- `from_segments(segments)` → mine candidates (already enriched + scored)
- `from_clips(clip_specs)` → assemble candidates (one visual analysis per clip)

---

## 3. The shared chain (8 stages)

### Stage 1 — Understand every input
Transcribe + diarise where there's speech; extract the audio energy curve; analyse
visuals per clip — scene type, dominant motion, framing, composition, and a frame
embedding for similarity.

**Implementation (`clip_analysis.py`)** — ffmpeg only, no torch/CLIP/Pillow/numpy:
- **Perceptual aHash** — 8×8 grayscale frame → 64-bit average hash (for
  visual-similarity / match-cut checks).
- **Colour signature** — 4×4 RGB → coarse tonal fingerprint.
- **Motion score** — mean frame-to-frame difference over sampled frames.
- **Brightness + duration** — from the sampled frames + `ffprobe`.
- `clip_similarity(a, b)` combines **structure (aHash) + tone (colour)** so uniform
  frames (which give a degenerate aHash) still discriminate by colour.
- All ffmpeg work runs in `run_in_executor` (off the event loop) with a stub fallback.

Mine speech analysis reuses the existing transcription + 6-layer intelligence
(`transcription.py`, `intelligence.py`).

### Stage 2 — Score
Per-segment when mining, per-clip when assembling. **The archetype defines what
"best" means** — a hype reel rewards motion and energy peaks, an interview clip
rewards a self-contained idea, an ad rewards the product moment.

**Implementation (`selection.py`)** — archetype-weighted scoring. Assemble clips
carry `energy`/`engagement_score` derived from motion (a visual-energy proxy) so the
same scorer works with no transcript.

### Stage 3 — Select
Pick the subset that fits the target duration and the archetype's structure. Drop
dead takes, the shaky clip, the one that repeats another. Returns `selected_ids` +
selection metadata.

### Stage 4 — Order / sequence *(the new core for multi-clip)*
Arrange keepers into an **arc** rather than upload order.

**Implementation (`sequencing.py`)** — `order(candidates, archetype, source_mode, beats)`:
- **Energy arc** — open strong, vary intensity, build to a late peak, resolve. Greedy
  construction: open on the strongest shot, then at each step pick the candidate whose
  energy best matches the arc target while avoiding visual similarity to the previous.
- **Visual variety** — never place two visually-similar shots back to back
  (`clip_similarity` gate ≈ 0.82); near-duplicates get separated.
- **Continuity** — chronological by source timestamp for narrative archetypes
  (educational, testimonial, podcast clip) or the mine path.
- **Beat-driven** — when beats are available, cuts are flagged to land on them
  (`on_beat`); the actual trimming is applied at render.

Returns the ordered list (re-timed onto a fresh 0-based timeline) + meta:
`{strategy, order, adjacent_similarity, total_duration, beat_driven}`.

### Stage 5 — Transitions
Pick a transition per cut instead of one style everywhere.

**Implementation (`transitions.py`)** — `plan_transitions(sequence, archetype, intensity, beats)`:
- **hard cut** — default, most cuts.
- **match cut** — adjacent clips are visually similar (composition/subject).
- **whip / slide** — strong directional motion; disguises the cut, adds energy.
- **crossfade / dissolve** — tonal or time shift, slower/emotional beats.
- **beat cut** — fires exactly on a beat.
- **Gated by intensity:** `< 0.3` → almost all hard + occasional dissolve; `0.3–0.6`
  → hard default, crossfade on calm moments, beat cuts; `> 0.6` → whips on motion,
  beat cuts, fewer plain hard.
- Each maps to an ffmpeg **xfade** name + duration (hard uses a near-instant fade so
  the xfade chain stays uniform).

### Stage 6 — Insertion intelligence *(mainly the mine path)*
For each segment, decide **original footage vs. insert**. If insert: **retrieve**
from the repurpose library / stock first, **else generate**. Placed at the exact
timestamp, Ken-Burns'd, sized to the safe zone.

**Implementation (`insertion.py`)** — `plan_inserts(segments, assets, archetype)`:
- `match_asset(concept, assets)` — keyword overlap on a library asset's label + tags.
- Per b-roll opportunity: matched asset → `source: "retrieve"`; no match → `source:
  "generate"` (falls back to the existing `broll_generator`). No opportunity → keep
  original.
- Returns `{segment_id, timestamp, source, asset_url?, concept, ken_burns, safe_zone}`.

### Stage 7 — Sound design
The "risers and stuffs", gated by intensity.

**Implementation (`sound_design.py`)** — `plan_sound(sequence, transitions, archetype, intensity)`:
- **Risers / whooshes** ramp into soft transitions.
- **Impacts / booms** land on hard/beat cuts.
- **Sub-drops** under the single strongest moment.
- Density scales with intensity: `< 0.25` → no transition SFX; higher → more.
- Returns a placement plan `{kind, at, asset, gain}`. SFX files are mixed only if the
  asset exists (graceful — no assets → plan only).

### Stage 8 — Captions, music, reframe, export
- **Captions** — word-level where there's speech (`ass_captions.py`), density set by
  the archetype.
- **Music** (`music_match.py`) — `select_music(archetype, segments, intensity, beats)`:
  archetype sets a default register; the content's dominant emotion nudges it; resolves
  to a library file; beat-aligned; auto-ducked under speech. (CLAP-style match without
  torch.)
- **Reframe** (`reframe.py`) — `reframe_filter(w, h, focus_x, focus_y)`: scale-to-fill +
  crop around a focus point (center fallback; a subject box can be passed in). Any source
  aspect → 9:16 without letterboxing.
- **Render** (`assembly_b.py`) — reframe each clip, apply the transition plan as an
  ffmpeg **xfade chain**, lay the music bed, export. The disclosure/watermark pass
  (`disclosure.py`) runs last if enabled. *(Legacy direct render — used only when no
  EDL exists; once the editor is open the EDL render path takes over, see §3.5.)*

---

## 3.5. The editable EDL timeline (the editor layer)

Stages 1–8 produce an **auto-edit**. Instead of rendering it straight to a file, Cue
now **seeds an EDL** (edit decision list) from it — the editable multi-track timeline
the user works on before export. This is the layer that turns "one-shot render" into
"a real NLE."

**Two invariants**
1. **Once an EDL exists it is the single source of truth for render.** The auto-edit
   (segments + `render_spec`) only *seeds* it; user edits take precedence and are never
   silently overwritten by re-analysis (`edl_origin == "edited"` is never auto-clobbered
   — only an explicit *revert to auto* rebuilds it).
2. **Strictly additive + backward compatible.** The EDL is a new nullable column; when
   `edl IS NULL`, every legacy path (mine / assemble / Pipeline A) runs exactly as before.

**The model — independent audio + video.** Each spine clip becomes a **linked
video(v1)+audio(a1) pair** (shared `link_group_id`). AI cutaways (the §3 stage-6
inserts) land **video-only on v2**, overlapping v1 in time but leaving a1 untouched →
an **L-cut by construction**, so filling a mid-dialogue gap never produces an audible
cut. Unlinking a pair lets video and audio be trimmed independently (J/L-cuts).

- **Mine** → one continuous v1+a1 spine over the source file (unbroken dialogue on a1),
  with segment structure surfaced as ruler markers and b-roll inserts on v2.
- **Assemble** → one linked pair per ordered clip, back-to-back, with the §3 transitions
  mapped onto the v1 cuts.

**EDL shape** (stored in `ProjectVideo.edl`): `{version, revision, origin, auto_signature,
duration, fps, sources[], tracks[] (v2,v1,a1,a2), items[], transitions[], captions[],
markers[], meta}`. Each **item**: `{id, track_id, source_id, kind, in_point, out_point,
timeline_start, timeline_end, speed, link_group_id, link_state, enabled, label, reframe,
origin, insert_meta}`.

**Build → edit → render**
- **Build** (`services/edl_builder.py` · `build_edl`) — segments + `render_spec` → the
  auto EDL (`origin:"auto"`, `revision:0`). `probe_has_audio` decides whether an insert
  needs L-cut protection.
- **Edit** — the frontend mutates the EDL through pure transforms (`lib/edl/ops.ts`):
  move, drag-trim, ripple/lift delete, razor split, link/unlink, transition edit,
  reframe, markers — each enforcing link-group integrity + snapping. Undo/redo + autosave
  in the store (`store/edl.ts`).
- **Render** (`services/assembly_edl.py` · `render_edl`) — EDL → ffmpeg: the v1 xfade
  chain (identical construction to `assembly_b`, so export quality matches) + v2 inserts
  composited via `overlay` (PTS-shifted into their window) + an independent a1 dialogue
  bed + ducked music. `proxy=True` renders a fast 540p preview. Captions skip cleanly
  when libass is absent.

**Preview** is server-rendered: on each edit the store debounces and POSTs a low-res
proxy render; the result swaps into the player (cache-busted by `revision`) over the
WebSocket. (Approach A — the EDL is designed so client-side compositing can drop in later.)

---

## 4. How the Creative Brief drives Pipeline B

The brief (filled in the intake questionnaire) is a structured object that travels
through the entire chain. Nothing downstream is hardcoded.

| Brief field | Stage it configures |
|---|---|
| `archetype` | Scoring ("best"), sequencing strategy, cut rhythm, caption density, default intensity |
| `source_mode` (mine/assemble) | Which input shape / which candidate-pool builder |
| `output.duration_target` | Selection (how much to keep) |
| `audience`, `language` | Caption + VO language |
| `message` (core/CTA/claims) | Selection + ordering bias for ad/marketing; surfaces disclaimers |
| `tone` (emotional register) | Music mood-match register |
| `casting` | Locally-authentic generated *inserts* |
| `intensity` | Master gate on transition + SFX aggressiveness |
| `brand` (ai_disclosure, watermark) | Export disclosure pass |

**Same footage, different cut:** the same batch tagged "ad" is ordered toward a
product-and-CTA structure; tagged "highlight reel" it becomes an energy arc to music;
tagged "podcast clip" the mine path finds the self-contained moment.

### The intensity dial
The whole pipeline's SFX + transition aggressiveness sits behind **one dial tied to
the archetype** (`resolve_intensity(archetype, brief.intensity)`). An ad runs hot; an
educational explainer runs restrained (one riser per section, no booms); a cinematic
story uses tonal swells not whooshes. Default to the archetype, let the user override
in the brief or at export. Overdone SFX/transitions are the #1 tell of a templated
auto-editor — the intensity gate is what keeps it tasteful.

---

## 5. Data flow

```
Brief (archetype + source_mode + …)
        │
        ▼
┌─────────────────── Pipeline B engine ───────────────────┐
│ 1. Understand   clip_analysis (aHash, colour, motion)   │
│ 2. Score        selection      ◄── archetype            │
│ 3. Select       selection      ◄── duration_target      │
│ 4. Sequence     sequencing     ◄── archetype/source     │
│ 5. Transitions  transitions    ◄── intensity            │
│ 6. Insertion    insertion + library                     │
│ 7. Sound        sound_design   ◄── intensity            │
│ 8. Music        music_match    ◄── tone                 │
│    Captions     ass_captions   ◄── language             │
│    Reframe      reframe → 9:16                           │
└─────────────────────────────────────────────────────────┘
        │  auto-edit (segments + render_spec)
        ▼
   edl_builder.build_edl  →  EDL (auto)  ──────────────┐
        │                                              │
        ▼                                              │
┌──────── editable timeline (the editor) ────────┐     │
│ Timeline.tsx + lib/edl/ops.ts (move/trim/razor │     │  user edits
│ /ripple/link-unlink) · undo/redo · autosave    │◄────┘  take precedence
│ PreviewPlayer ◄── debounced 540p proxy (WS)     │
└─────────────────────────────────────────────────┘
        │  EDL (edited or auto)
        ▼
   assembly_edl.render_edl  (v1 xfade chain + v2 overlay
   + independent a1 audio + ducked music) + disclosure
        │
        ▼
   Reel — editable per user, different cut per brief, same footage
```

---

## 6. Architecture

### Services (`backend/services/`)
| File | Role |
|---|---|
| `clip_analysis.py` | Per-clip aHash / colour / motion / brightness (ffmpeg only) |
| `candidate_pool.py` | Unify mine (segments) + assemble (clips) into one scored pool |
| `selection.py` | Archetype-weighted scoring + select keepers |
| `sequencing.py` | Energy-arc / continuity ordering + visual-variety gate |
| `transitions.py` | Per-cut transition selection, intensity-gated |
| `insertion.py` | Retrieve-from-library-else-generate per opportunity |
| `sound_design.py` | Riser/impact/sub-drop placement plan, intensity-gated |
| `music_match.py` | Mood→register music selection + beat-align (no torch) |
| `reframe.py` | Auto-reframe any aspect → 9:16 (subject-aware crop, center fallback) |
| `assembly_b.py` | Stitch the sequence (xfade chain) + reframe + music *(legacy direct render; used when no EDL)* |
| `edl_builder.py` | Build the editable EDL from segments + `render_spec` (linked v1/a1 spine + v2 inserts) |
| `assembly_edl.py` | Render the EDL → ffmpeg (v1 xfade chain + v2 overlay + independent a1 + ducked music + proxy mode) |
| `disclosure.py` | AI-disclosure metadata + visible watermark badge (post-pass) |
| (reused) `transcription.py`, `intelligence.py`, `beats.py`, `ass_captions.py`, `broll_generator.py` | Speech understanding, beats, captions, generation |

### API endpoints
| Method + path | Purpose |
|---|---|
| `POST /api/upload/{video_id}/source` | Mine — upload one long file |
| `POST /api/transcribe/{video_id}` | Mine — transcribe + diarise |
| `POST /api/analyse/{video_id}` | Mine — segment + score + b-roll opportunities |
| `POST /api/assemble/{video_id}/clips` | Assemble — multi-file upload → analyse → select → sequence (background) |
| `GET  /api/assemble/{video_id}/sequence` | Assemble — ordered sequence + selection/sequence meta |
| `POST /api/library/upload` · `GET /api/library` · `DELETE /api/library/{id}` | Repurpose library CRUD |
| `POST /api/library/plan-inserts/{video_id}` | Insertion plan (retrieve vs generate) |
| `GET  /api/beats/{video_id}` | Beat detection (madmom, optional) |
| `GET  /api/edl/{video_id}` | The editable EDL (lazily built + persisted on first open) |
| `PUT  /api/edl/{video_id}` | Replace EDL (explicit save + version snapshot) |
| `POST /api/edl/{video_id}/autosave` | Debounced save (no snapshot) |
| `POST /api/edl/{video_id}/rebuild?force=` | Re-seed from analysis; `force=true` = revert-to-auto |
| `POST /api/edl/{video_id}/proxy-render` | Debounced low-res preview render (single-flight; result over WS) |
| `GET  /api/edl/{video_id}/versions` | EDL snapshot history |
| `POST /api/render/{video_id}/start` | Render — EDL (if present) / assemble (sequence) / mine (source file); `spec.proxy=true` = draft export |
| `GET  /api/render/{video_id}/status` | Poll render status + preview URL |

### Data model (`models/project.py`)
- **`ProjectVideo`** — `segments` (JSON) holds mine segments **or** the ordered
  assemble clips; `render_spec` (JSON) holds `source_mode`, `candidate_pool`,
  `selection`, `sequence`, `transitions`, `music`, `sound`, `inserts`, etc. **EDL editor
  columns:** `edl` (JSON, the editable timeline), `edl_version` (int, `== edl.revision`),
  `edl_origin` (`auto` | `edited`), `proxy_url` (low-res preview render).
- **`EDLVersion`** — EDL snapshot history (`video_id`, `revision`, `edl`, `label`,
  `created_at`) for rollback. New table.
- **`RepurposeAsset`** — the library: `label`, `storage_path`, `kind`, `tags`,
  `ahash` (hex), `duration`. New table, created on startup by `create_all` (no migration).
- **`CreativeBrief`** — `archetype`, `source_mode`, `intensity`, `audience`,
  `message`, `tone`, `casting`, `brand`, `output` — read throughout.

> **Schema note:** `create_all` only *creates* missing tables, never alters existing
> ones — so the new `ProjectVideo` columns are added idempotently in `db.database.init_db`
> via Postgres `ALTER TABLE … ADD COLUMN IF NOT EXISTS` (no Alembic). Add future
> additive columns to `_ENSURE_COLUMNS` there.

### Render routing (`api/render.py` → `_run_render`)
```
if video.edl:                     # EDL editor — source of truth once it exists
    assembly_edl.render_edl(...)  #   (mine, assemble, or user-edited)
elif video.source_file_path:      # mine — legacy direct edit of uploaded footage
    _ffmpeg_render(...)
elif render_spec["sequence"]:     # assemble — legacy stitch of ordered clips
    assembly_b.assemble_render(...)
else:                             # (Pipeline A) — storyboard stills
    assembly_a.assemble_from_storyboard(...)
# then: disclosure/watermark post-pass if brand opts in
# (spec.proxy=true → assembly_edl renders a fast low-res draft instead)
```

---

## 7. Implementation constraints (deliberate)

- **Zero new heavy dependencies.** All visual analysis is ffmpeg + pure Python —
  no torch / CLIP / Pillow / numpy (not installed; would block the event loop).
- **Strictly additive schema.** Only new tables; `create_all` handles them, no migration.
- **Graceful degradation.** Captions skip cleanly on ffmpeg builds without libass;
  music/SFX skip when no asset files exist; clip analysis returns a stub on failure.
  Everything is real on a production ffmpeg build with assets in `uploads/music` and
  `uploads/sfx`.

---

## 8. Status lifecycle

```
Mine:     draft → uploaded → transcribing → transcribed → analysing → analysed → rendering → ready
Assemble: draft → analysing (upload+analyse+select+sequence) → analysed → rendering → ready
```
At `analysed` the studio opens the **EDL editor**: `GET /api/edl` lazily builds the auto
EDL and the scrubbable multi-track timeline appears within seconds. Edits autosave and
trigger a debounced **proxy preview** render (does not change `status`; the proxy swaps in
over the socket). The final/`ready` render is the full-quality export from the edited EDL.

Real-time progress — and the `proxy_ready` / `proxy_error` preview events — are pushed over
WebSocket at `/ws/{video_id}`.

---

## 9. Frontend

- **Studio → Upload** (`UploadPanel.tsx`) — a **Mine / Assemble** toggle; assemble
  supports multi-file selection → `POST /api/assemble/{video}/clips`.
- **Studio → EDL editor** — for Pipeline B once there's footage, `StudioEditor` swaps in
  the editable timeline:
  - `Timeline.tsx` — multi-track surface (v2 inserts / v1 / a1 / a2 + caption + marker
    lanes): draggable clips, trim handles, razor split, link/unlink, editable transition
    chips, gap visualisation, mute/lock.
  - `PreviewPlayer.tsx` — phone-framed player on the debounced **proxy**, playhead synced
    both ways; drag the focus dot to set a clip's manual reframe.
  - `EditorToolbar.tsx` — select/razor tool, snap, undo/redo, save, revert-to-auto.
  - State + pure ops: `store/edl.ts` (undo/redo + autosave + proxy over WS) and
    `lib/edl/ops.ts` (all move/trim/ripple/link math).
- **/library** (`app/library/page.tsx`) — upload reusable clips (label + tags) and
  browse the grid; this is the store insertion retrieves from.
- **Export** (`ExportPanel.tsx`) — platform, captions, the **intensity dial** (writes
  the brief), a **Draft (proxy) / Final** quality toggle, and render (the edited EDL).

---

## 10. Verification (what's been proven)

- **Sequencing:** 6 clips → ordered `[1,3,4,0,2,5]` (energy arc, **not** upload order),
  adjacent similarity ≤ 0.67, near-duplicates separated.
- **Selection:** 6 clips → 5 kept, 1 dropped.
- **Insertion:** "city skyline" concept → retrieve the matching library asset; an
  unmatched concept → generate.
- **Assemble render:** mixed-aspect clips (640×360, 480×480, 320×568, 720×1280) all
  reframed to 1080×1920; xfade transitions applied.
- **Intensity gate:** same reel at 0.2 → `{dissolve:1, hard:2}` + no SFX; at 0.9 →
  `{hard:3}` + `{sub_drop:1, impact:3}`.
- **Route-level:** assemble reel renders via the export endpoint to a downloadable
  9:16 video.
- **EDL build:** mine → one continuous v1+a1 spine (0→6s) + the insert on v2; assemble
  → clips back-to-back with transitions mapped onto the v1 cuts.
- **L-cut (independent A/V):** a v2 insert overlays the video at 2–4s while the a1 audio
  spans the full 6s uncut — verified end-to-end: insert visibly composited at 3s (frame
  diff ≈ 145/255 vs the source), output audio duration 6.0s (no cut/pop).
- **Proxy + draft:** proxy render = 540p; full export = 1080×1920; captions skip cleanly
  on a no-libass ffmpeg build.
- **Schema:** `init_db` adds the EDL columns to an existing `project_videos` + creates
  `edl_versions`; server boots `db: ok` with all `/api/edl` routes registered.

---

## 11. Not yet built / future

**EDL editor — deferred to v2/v3** (the schema/hooks already exist):
- **Slip / roll / slide** trims (v1 ships move, drag-trim, ripple, razor, link/unlink).
- **Per-clip colour grade + speed UI** (the `speed`/`reframe` fields exist; no UI yet).
- **Thumbnail filmstrips + real audio waveforms** on clips (v1 uses solid colour blocks).
- **Version-history restore UI** (the `edl_versions` table + `GET …/versions` ship; no panel).
- **Full 3-way reconciliation** of an edited EDL against re-analysis (v1 is conservative —
  it never auto-overwrites an edited EDL; revert-to-auto is explicit).
- **Client-side compositing preview** (Approach B — frame-accurate scrub in-browser; the
  EDL is designed so it drops in over the current server-proxy preview).

**Pipeline-level future:**
- **Mine sound-design + insertion mixing** into the final render (plans exist; asset files
  + mix step pending).
- **True subject tracking** for reframe (currently center-crop fallback; the EDL's manual
  reframe focus point bridges this for now).
- **CLAP audio-text** music match (currently archetype + emotion heuristic).
- **Beat-snapped clip trimming** at render (beats are detected + flagged on the EDL).
- **Filler-word removal + jump-cut smoothing** on the mine path.
- **Ship SFX/music asset libraries** under `uploads/sfx` and `uploads/music`.

