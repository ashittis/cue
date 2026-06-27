# Pipeline B — "Footage → Reel" (Editor)

How Cue turns **raw footage you upload** into an edited short — transcribe, analyse, auto-seed an editable multi-track timeline (an **EDL**), let you cut/trim/reframe it on screen, and export.

Where Pipeline A *generates* pixels from a brief, Pipeline B *edits* footage you already have. The defining idea of the v2 editor is an **EDL (edit decision list)** that the AI only **seeds** — once it exists, the user owns it and the AI never auto-clobbers it.

---

## 1. The two pipelines

You pick one when you create a project; it's stored as `pipeline_type` on the project ([project.py:20](../backend/models/project.py#L20)).

| | **Pipeline A — Script → Video** | **Pipeline B — Footage → Reel** |
|---|---|---|
| You start with | An **idea / brief** (no footage) | **Raw footage** you upload |
| AI does | Writes script, generates images + VO | Transcribes, analyses, **seeds** edit decisions |
| You get | Stills + VO + music → video | An **editable EDL timeline** you finish + export |
| Code | [assembly_a.py](../backend/services/assembly_a.py) | [edl_builder.py](../backend/services/edl_builder.py), [assembly_edl.py](../backend/services/assembly_edl.py) |

The render endpoint decides which path to run by inspecting the project — `edl` present → the Pipeline B EDL render; else `source_file`/`sequence` → legacy B; else a `script` → Pipeline A ([render.py:88-131](../backend/api/render.py#L88-L131)).

The rest of this doc is **Pipeline B only**.

---

## 2. The big picture — data flow

```
┌─────────────────────────────────────────────────────────────┐
│  STEP 0 — Upload footage                       api/upload.py │
│  One long file (MINE) or many clips (ASSEMBLE)               │
└───────────────────────────────┬─────────────────────────────┘
                                 │  transcribe (AssemblyAI) → words + segments
                                 ▼
┌─────────────────────────────────────────────────────────────┐
│  STEP 1 — Analyse                  api/analyse → intelligence│
│  archetype-aware enrich segments + score/select keepers     │
│  → b-roll OPPORTUNITIES (each with a "why"/reason)          │
└───────────────────────────────┬─────────────────────────────┘
                                 │  seed (lazy, on first editor open)
                                 ▼
┌─────────────────────────────────────────────────────────────┐
│  STEP 2 — Build EDL                  services/edl_builder.py │
│  spine = linked v1(video)+a1(audio) pairs; v2 = inserts     │
│  opportunities → opt-in SUGGESTION markers (NOT placed)     │
│  → ProjectVideo.edl  (origin "auto", revision 0)            │
└───────────────────────────────┬─────────────────────────────┘
                                 │  user edits (undo/redo + autosave over WS)
                                 ▼
┌─────────────────────────────────────────────────────────────┐
│  STEP 3 — Edit on the timeline       Timeline / store/edl.ts│
│  trim/split/ripple/reframe/link · approve b-roll suggestions│
│  debounced low-res PROXY preview (server-rendered)          │
└───────────────────────────────┬─────────────────────────────┘
                                 │  POST /api/render/{id}/start
                                 ▼
┌─────────────────────────────────────────────────────────────┐
│  STEP 4 — Export               services/assembly_edl.py      │
│  xfade-chain v1 · overlay v2 (L-cut) · trim a1 · duck music │
│  → final MP4                                                │
└─────────────────────────────────────────────────────────────┘
```

Two source shapes flow through the same machinery:

- **`mine`** — one long file → a **single continuous spine pair** (v1+a1), so dialogue on a1 is unbroken and b-roll cutaways ride over it on v2. Segment structure is surfaced as ruler/chapter markers.
- **`assemble`** — many clips → one linked spine pair per ordered clip, back-to-back, with the `render_spec` transitions mapped onto the v1 cuts.

---

## 3. The EDL — the source of truth

`ProjectVideo.edl` is a JSON column. Once it exists it is **the** thing that renders ([render.py:89-104](../backend/api/render.py#L89-L104)); the auto-analysis (segments + `render_spec`) only **seeds** it.

Built by [`build_edl()`](../backend/services/edl_builder.py#L166-L315). Shape:

```python
{
  "version": 1, "revision": 0, "origin": "auto",
  "auto_signature": "sha1:…",      # hash of the analysis it was seeded from (stale-detection)
  "duration": …, "fps": 30, "frame": 1080,
  "sources":    [ {id, kind, url, path, duration, has_audio} ],
  "tracks":     [ V2·Inserts, V1, A1·Dialogue, A2·Music ],
  "items":      [ … ],            # clips on tracks (the timeline)
  "transitions":[ … ],            # cuts/xfades between consecutive v1 items
  "captions":   [ … ],            # word-level karaoke lines from the transcript
  "markers":    [ … ],            # chapter + beat ruler markers
  "suggestions":[ … ],            # opt-in b-roll markers (NOT placed items)
  "overlays":   [],               # text overlays
  "meta":       { platform, intensity, archetype, source_mode, beats, music },
}
```

### Tracks ([edl_builder.py:194-203](../backend/services/edl_builder.py#L194-L203))

| Track | What rides on it |
|---|---|
| **V2 · Inserts** | AI cutaways / approved b-roll (video-only) |
| **V1** | The spine video |
| **A1 · Dialogue** | The spine audio (continuous in `mine`) |
| **A2 · Music** | Library bed, sidechain-ducked under dialogue |

### The core trick — independent audio + video (L-cut)

Each spine clip is a **linked pair**: a video item on **v1** + an audio item on **a1** sharing a `link_group_id` ([`add_pair`](../backend/services/edl_builder.py#L208-L224)). AI cutaways land **video-only on v2**, overlapping v1 but leaving a1 untouched. So filling a mid-dialogue gap with b-roll never chops the audio — an **L-cut**, no audio pop. This is what [assembly_edl.py](../backend/services/assembly_edl.py) preserves at render: v2 inserts are `overlay`-composited onto the video chain only (`enable='between(t,a,b)'`), while a1 keeps playing underneath.

---

## 4. The opt-in suggestion model (footage stays untouched)

The premise of the **Mine** path: the AI **never auto-places anything**. Your footage enters the timeline exactly as uploaded.

Instead, each segment's b-roll opportunities become `edl.suggestions[]` **markers** — not v2 items — built by [`_build_suggestions()`](../backend/services/edl_builder.py#L96-L131). Each marker carries a `reason`/"why" (from [intelligence.py](../backend/services/intelligence.py)), a `concept`, a window, and a `source`:

- library keyword match (`match_asset`) → `status: "ready"`, `source: "retrieve"` (already previewable)
- no match → `status: "proposed"`, `source: "generate"` (you generate a preview)

**Lifecycle:** click a marker → [SuggestionPanel.tsx](../frontend/components/studio/SuggestionPanel.tsx) → **Generate preview** (reuses `POST /api/broll/{id}/generate`, which broadcasts `broll_ready` over WS) → **Approve** ([`ops.approveSuggestion`](../frontend/lib/edl/ops.ts#L363) materialises a v2 layer from the preview URL) or **Reject** ([`ops.rejectSuggestion`](../frontend/lib/edl/ops.ts#L391)).

**Analyse selection** — region-scoped re-understanding: select a range → `POST /api/analyse/{id}/selection {start,end}` ([analyse.py:114-134](../backend/api/analyse.py#L114-L134)) re-analyses only the overlapping segments. [`merge_suggestions()`](../backend/services/edl_builder.py#L134-L163) refreshes the in-window markers while **preserving** approved/rejected decisions and everything outside the window. A `suggestions_updated` WS event tells the editor to `GET /api/edl/{id}/suggestions` and refresh markers **without** reloading (and clobbering) the EDL you're editing.

> The untouched-footage premise is **Mine-only**. The `assemble` path keeps its auto-sequencing (clips placed back-to-back with transitions).

---

## 5. The edit operations (client-side, undoable)

All ripple/link/trim math lives in [frontend/lib/edl/ops.ts](../frontend/lib/edl/ops.ts) — pure `EDL → EDL` transforms, so every edit is undoable and autosavable. The store ([frontend/store/edl.ts](../frontend/store/edl.ts)) wraps them with undo/redo history, debounced autosave, and a debounced proxy re-render.

| Operation | Function |
|---|---|
| Move / snap | [`moveItem`](../frontend/lib/edl/ops.ts#L78), [`snapTime`](../frontend/lib/edl/ops.ts#L58) |
| Trim | [`trimItem`](../frontend/lib/edl/ops.ts#L99) |
| Split | [`splitItem`](../frontend/lib/edl/ops.ts#L160) |
| Delete (lift / ripple) | [`liftDelete`](../frontend/lib/edl/ops.ts#L192), [`rippleDelete`](../frontend/lib/edl/ops.ts#L203) |
| Link / unlink pair | [`linkToggle`](../frontend/lib/edl/ops.ts#L218) |
| Reframe (9:16 focus) | [`setItemReframe`](../frontend/lib/edl/ops.ts#L237) |
| Speed / volume / fades | [`setItemSpeed`](../frontend/lib/edl/ops.ts#L250), [`setItemVolume`](../frontend/lib/edl/ops.ts#L265), [`setItemFade`](../frontend/lib/edl/ops.ts#L275) |
| Color / Ken Burns | [`setItemColor`](../frontend/lib/edl/ops.ts#L287), [`setItemKenBurns`](../frontend/lib/edl/ops.ts#L296) |
| Transitions | [`setTransition`](../frontend/lib/edl/ops.ts#L229) |
| Captions / overlays / markers | [`editCaption`](../frontend/lib/edl/ops.ts#L304), [`addOverlay`](../frontend/lib/edl/ops.ts#L324), [`addMarker`](../frontend/lib/edl/ops.ts#L313) |
| Track mute/solo/lock | [`setTrackFlag`](../frontend/lib/edl/ops.ts#L350) |
| Cleanup cuts | [`deleteTimeRanges`](../frontend/lib/edl/ops.ts#L461) — applies silence/filler ranges as one undoable transform |

**Cleanup helpers** the editor can ripple-cut in one shot: `GET /api/edl/{id}/silences` (silent gaps from word timings) and `GET /api/edl/{id}/fillers` (um/uh/you-know spans) ([edl.py:177-196](../backend/api/edl.py#L177-L196)) — the cut itself is applied client-side via `deleteTimeRanges` so it stays undoable.

---

## 6. Persistence & preview (the API)

[api/edl.py](../backend/api/edl.py):

| Endpoint | Purpose |
|---|---|
| `GET  /api/edl/{id}` | Return the EDL; **lazily build** the auto EDL on first open ([edl.py:69-93](../backend/api/edl.py#L69-L93)) |
| `PUT  /api/edl/{id}` | Explicit save → bumps revision, **snapshots** prior into `edl_versions` |
| `POST /api/edl/{id}/autosave` | Debounced save, no snapshot (keeps version history lean) |
| `POST /api/edl/{id}/rebuild` | Re-seed from analysis — **preserves an edited EDL** unless `?force=true` |
| `POST /api/edl/{id}/proxy-render` | Single-flight low-res preview; new request supersedes in-flight |
| `GET  /api/edl/{id}/versions` | Snapshot history (restore UI deferred) |
| `GET  /api/edl/{id}/suggestions` | Just the markers — refresh after `suggestions_updated` |

**Key invariants:**
- An EDL that has been edited (`edl_origin == "edited"`) is **never auto-overwritten** by a rebuild ([edl.py:147-149](../backend/api/edl.py#L147-L149)).
- **Proxy renders are single-flight** per video — a new edit's preview always supersedes a stale one ([edl.py:199-212](../backend/api/edl.py#L199-L212)).

**Preview = Approach A** (server-rendered low-res proxy, 540×960). `_run_proxy` renders off the request path via `render_edl(..., proxy=True)` and broadcasts `proxy_ready` over WS ([edl.py:215-245](../backend/api/edl.py#L215-L245)). Client-side compositing (Approach B) is deferred.

---

## 7. Export (final render)

When `video.edl` is set, render dispatches to [`render_edl()`](../backend/services/assembly_edl.py#L168) ([render.py:88-104](../backend/api/render.py#L88-L104)). The ffmpeg graph keeps audio and video independent:

- **V1 base** — trim + reframe each v1 item, xfade-chain them using the EDL transitions (same construction as `assemble_b`, so export quality matches).
- **V2 overlays** — each insert reframed and `overlay`-composited onto the base, gated with `enable='between(t,a,b)'` — **video chain only**, so audio underneath is never cut.
- **A1 audio** — built separately by trimming + delaying each a1 item; a continuous dialogue item keeps playing under a v2 cutaway.
- **A2 music** — library bed (`select_music`), sidechain-ducked under dialogue.

Graceful degradation: inserts whose source file isn't resolvable (e.g. a not-yet-generated b-roll) are **skipped, not fatal**; captions skip on a libass-less ffmpeg (see local dev note); no audio → silent video. `proxy=True` → fast low-res preview, no captions.

> Local dev caveat: burning captions needs `libass`; the dev ffmpeg may lack it, in which case captions are skipped gracefully.

---

## 8. Schema (additive, no Alembic)

New tables and columns ship without migrations. [`db/database.init_db`](../backend/db/database.py) runs `create_all` (new tables: `edl_versions`, …) **plus** Postgres `ALTER TABLE … ADD COLUMN IF NOT EXISTS` for new columns on existing tables (`create_all` never alters existing tables). The EDL columns on `ProjectVideo` — `edl`, `edl_version`, `edl_origin`, `proxy_url` — are added that way. Add future additive columns to `_ENSURE_COLUMNS` there.

---

## 9. What's deferred to v2/v3

Intentionally cut from the shipped v1 (schema/hooks already exist):

- slip / roll / slide trims
- per-clip color-grade + speed **UI** (the EDL fields exist; ops apply them)
- thumbnail filmstrips + real audio waveforms
- version-history **restore UI** (the `edl_versions` table ships; no panel)
- full 3-way reconciliation (v1 simply never auto-overwrites an edited EDL)
- client-side compositing preview (Approach B)

---

## 10. File map

| Concern | File | Key lines |
|---|---|---|
| Render dispatch | [render.py](../backend/api/render.py) | 88-131 |
| EDL builder (seed) | [edl_builder.py](../backend/services/edl_builder.py) | 96-315 |
| EDL render (export) | [assembly_edl.py](../backend/services/assembly_edl.py) | 168 |
| EDL API | [edl.py](../backend/api/edl.py) | 69-245 |
| Analyse / re-analyse | [analyse.py](../backend/api/analyse.py) | 46-173 |
| Segment intelligence | [intelligence.py](../backend/services/intelligence.py) | — |
| Upload | [upload.py](../backend/api/upload.py) | — |
| Edit ops (ripple/link) | [ops.ts](../frontend/lib/edl/ops.ts) | 36-461 |
| Editor store (undo/autosave/WS) | [edl.ts](../frontend/store/edl.ts) | 84-328 |
| Timeline UI | [Timeline.tsx](../frontend/components/studio/Timeline.tsx) | — |
| Preview player | [PreviewPlayer.tsx](../frontend/components/studio/PreviewPlayer.tsx) | — |
| Toolbar (analyse/cleanup) | [EditorToolbar.tsx](../frontend/components/studio/EditorToolbar.tsx) | — |
| B-roll suggestions | [SuggestionPanel.tsx](../frontend/components/studio/SuggestionPanel.tsx) | — |
