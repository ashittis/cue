# Pipeline A — "Script → Video" (Generative)

How Cue turns a **questionnaire + an idea** into a finished short-form video: script, storyboard, AI images, voiceover, and a arendered MP4.

This document focuses on the question most people ask: **how do the answers in the brief — especially the "type of video" — actually change what gets generated?**

---

## 1. The two pipelines

Cue has two ways to make a video. You pick one when you create a project ([CreateProjectModal.tsx:14-29](../frontend/components/projects/CreateProjectModal.tsx#L14-L29)) and it's stored as `pipeline_type` on the project ([project.py:20](../backend/models/project.py#L20)).

| | **Pipeline A — Script → Video** | **Pipeline B — Footage → Reel** |
|---|---|---|
| You start with | An **idea / brief** (no footage) | **Raw footage** you upload |
| AI generates | Script, storyboard, **images**, voiceover | Edit decisions (which clips, cuts, transitions) |
| Output | Stills + VO + music stitched into a video | An edited reel from your clips (EDL timeline) |
| Code | [frontend/app/pipeline-a/](../frontend/app/pipeline-a/), [assembly_a.py](../backend/services/assembly_a.py) | [edl_builder.py](../backend/services/edl_builder.py), [assembly_edl.py](../backend/services/assembly_edl.py) |

The render endpoint decides which pipeline to run by inspecting the project: a `script` present → Pipeline A; an `edl` or `source_file` → Pipeline B ([render.py:88-131](../backend/api/render.py#L88-L131)).

The rest of this doc is **Pipeline A only**.

---

## 2. The big picture — data flow

```
┌─────────────────────────────────────────────────────────────┐
│  STEP 0 — The Brief (questionnaire)         BriefWizard.tsx  │
│  Pick an ARCHETYPE ("type of video") + fill adaptive fields  │
│  → saved as a CreativeBrief (7 grouped JSON fields)          │
└───────────────────────────────┬─────────────────────────────┘
                                 │  PUT /api/brief/{project_id}
                                 ▼
┌─────────────────────────────────────────────────────────────┐
│  STEP 1 — Script generation                       script.py  │
│  idea + brief context + archetype → LLM prompt               │
│  → Gemini 2.5-flash (fallback GPT-4o)                         │
│  → returns { full_script, storyboard[ {beat, text, visual} ] }│
└───────────────────────────────┬─────────────────────────────┘
                                 │  per beat
                                 ▼
┌─────────────────────────────────────────────────────────────┐
│  STEP 2 — Storyboard images          broll_prompt_composer   │
│  beat + brief (locale/casting) + style → 6-layer image prompt│
│  → Imagen 3 (fallback OpenAI gpt-image-1)                     │
│  → one 9:16 still per beat                                    │
└───────────────────────────────┬─────────────────────────────┘
                                 │
                                 ▼
┌─────────────────────────────────────────────────────────────┐
│  STEP 3 — Assembly                                assembly_a │
│  stills + Ken Burns + captions + voiceover + music → MP4     │
└─────────────────────────────────────────────────────────────┘
```

The **archetype** (the "type of video") and the **brief fields** are the two things from the questionnaire that steer everything downstream. The next sections explain exactly how.

---

## 3. The questionnaire (the Brief)

Defined in [BriefWizard.tsx](../frontend/components/brief/BriefWizard.tsx); stored as a `CreativeBrief` ([project.py:188-218](../backend/models/project.py#L188-L218)).

### Step 1 — "What are you making?" → pick an archetype

This is the **type of video**. It is the single most important answer because it configures script structure, pacing, hook/CTA style, caption density, and music. Archetypes are defined in [archetypes.py:71-188](../backend/services/archetypes.py#L71-L188):

| Archetype | What it's for |
|---|---|
| `direct_ad` | Hard-sell product ad |
| `brand_marketing` | Soft, story-driven brand piece |
| `educational` | Teach something |
| `story` | Narrative / emotional |
| `podcast_clip` | Pull the best moment from a longer talk |
| `testimonial` | Customer proof, native/unpolished |

### Step 2 — Adaptive intake form

The fields shown **change based on the archetype** you picked — you only answer what's relevant. Core fields (`audience`, `language`) always show; the rest are pulled per archetype ([archetypes.py:70-188](../backend/services/archetypes.py#L70-L188)):

```python
"direct_ad":       ["product", "offer", "cta", "mandatory_claims", "banned_words"],
"brand_marketing": ["core_message", "brand_voice", "cta", "visual_refs"],
"educational":     ["teaching_points", "core_message", "visual_refs"],
"story":           ["story_premise", "emotional_register", "visual_refs"],
"podcast_clip":    ["topic_focus"],
"testimonial":     ["claim", "product", "core_message"],
```

Plus a **Localisation & Casting** section (`region`, `regional_appearance`, `wardrobe`, `settings`) and toggles for `ai_disclosure`, `watermark`, and an `intensity` dial (0–1, how aggressive SFX/transitions are).

### How it's stored — `CreativeBrief`

Seven grouped JSON blobs so new fields never need a DB migration ([project.py:188-218](../backend/models/project.py#L188-L218)):

```python
archetype: str         # the "type of video"
source_mode: str       # generate | mine | assemble
intensity: float       # 0..1
intent:   dict         # {goal}
audience: dict         # {audience, region, locale, language, platforms[]}
message:  dict         # {core_message, cta, must_say[], mandatory_claims[], banned_words[]}
tone:     dict         # {emotional_register, pacing, visual_refs[]}
brand:    dict         # {ai_disclosure, watermark}
casting:  dict         # {apparent_age, regional_appearance, wardrobe, settings, ...}
output:   dict         # {aspect_ratios[], duration_target, voice}
```

> **Why "v2"?** The recent *brief engine v2* commit replaced scattered, always-shown inputs with this adaptive, archetype-driven schema, and added the locale/casting block that flows into image prompts (see §5).

---

## 4. How the questionnaire shapes the **SCRIPT**

Script generation lives in [script.py](../backend/api/script.py). Two things feed the LLM prompt: the **archetype config** and the **brief context**.

### 4a. Brief → context

[`_brief_context()`](../backend/api/script.py#L259-L278) flattens the brief's `audience`, `message`, and `tone` groups into a context dict (request fields can override):

```python
ctx = {
  "audience": ..., "language": ..., "region": ..., "locale": ...,
  "core_message": ..., "cta": ..., "must_say": [],
  "mandatory_claims": [], "banned_words": [],
  "emotional_register": ...,
}
```

### 4b. Archetype → structure, hook & CTA policy

The archetype's `structure` becomes the **exact list of storyboard beats**, and its `hook`/`cta` policies + `default_pacing` become instructions. From [`_build_script_prompt()`](../backend/api/script.py#L281-L310):

```python
a = archetypes.get_archetype(archetype)
beats = " → ".join(a["structure"])     # e.g. "problem → solution → proof → offer → cta"

f"""You are writing a short-form video script for a "{a['label']}" piece.
Follow THIS structure exactly — one storyboard beat per stage: {beats}.
{_HOOK_POLICY[a['hook']]} {_CTA_POLICY[a['cta']]}

Idea: {req.idea}
Audience: {ctx['audience']}. {lang}
Emotional register: {ctx['emotional_register']}. Pacing: {a['default_pacing']}.
{core}{must}{claims}{banned}Target duration: {req.duration_seconds} seconds.
..."""
```

So the answers map onto the prompt like this:

| Questionnaire answer | Effect on the script |
|---|---|
| **Archetype** | The exact beat sequence, hook policy, CTA policy, pacing |
| `core_message` | "Core message to land: …" |
| `cta` | CTA wording + style |
| `must_say[]` | Lines included **verbatim** |
| `mandatory_claims[]` | Disclaimers inserted |
| `banned_words[]` | Words/topics the model must avoid |
| `language` | Written in that language, idiom preserved (e.g. Tanglish stays Tanglish) |
| `emotional_register` | Tone of the writing |
| `duration_seconds` | Target length |

**Model:** Gemini `gemini-2.5-flash` (JSON mode) → falls back to OpenAI `gpt-4o` → falls back to a deterministic [`_archetype_stub()`](../backend/api/script.py#L313-L329) if no AI key is set ([script.py:332-361](../backend/api/script.py#L332-L361)).

**Output:** `{ hook_variants, body, cta, full_script, storyboard[] }`, where each storyboard beat is `{ beat, text, visual, duration }`.

---

## 5. How the questionnaire shapes the **IMAGES**

This is the part people most want to understand. Each storyboard beat becomes one 9:16 still. The prompt is built by a **6-layer composer** ([broll_prompt_composer.py](../backend/services/broll_prompt_composer.py)) and rendered by [broll_generator.py](../backend/services/broll_generator.py).

### 5a. The "type of video" controls framing & blocking

Each beat has a type (hook, cta, story, …). The **beat type decides the camera language** of the image ([broll_prompt_composer.py:33-47](../backend/services/broll_prompt_composer.py#L33-L47)):

```python
_SEGMENT_BLOCKING = {
  "hook":  "Subject isolation, tight frame, urgency implied in composition",
  "cta":   "Direct address — subject clearly directed toward camera or action",
  "story": "Environmental context, subject in motion or mid-action within scene",
  ...
}
_SEGMENT_FRAMING = {
  "hook":  "Close-up to medium, 3/4 angle, shallow depth of field on subject",
  "cta":   "Medium, eye-level, clean uncluttered background",
  "story": "Medium-wide to wide, revealing environment and subject action",
  ...
}
```

Archetype beats (`problem`, `offer`, `teach`, …) are mapped onto these framing buckets via a canonical mapping in [archetypes.py](../backend/services/archetypes.py). So a `direct_ad`'s "problem" beat is framed as a "story" shot, etc. There are also **negative constraints** per beat type to ban clichés (talking-head pose, thumbs-up, drone city shot…).

### 5b. Locale & casting — the brief feeds *who and where*

This is the key v2 link between the questionnaire and the images. [`_locale_casting_block()`](../backend/services/broll_prompt_composer.py#L100-L122) reads `brief.audience` and `brief.casting` and injects an authenticity block:

```python
region = aud.get("region") or aud.get("locale")
cast_bits  = ["apparent_age", "regional_appearance", "wardrobe"]   # → "Casting — …"
world_bits = ["settings", "signage", "vehicles", "food", "architecture"]  # → "World — …"
```

Producing, for example:

```
[LOCALE & CASTING]
Region / cultural setting: 1980s South-Indian small town
Casting — apparent age: 25-35; regional appearance: South Indian; wardrobe: cotton veshti & saree
World — settings: small-town shops, scooters
Generate locally authentic people and places for this market — not generic Western stock.
```

> This is **descriptive only** — it shapes the look of generated, fictional people and places. Cue never targets or profiles real, identifiable people.

### 5c. The full 6-layer prompt

In order ([broll_prompt_composer.py:1-13, 125-263](../backend/services/broll_prompt_composer.py#L1-L13)):

1. **Visible scope** — `[VISIBLE: Name1, Name2]` or `[VISIBLE: NONE]`
2. **Campaign context** — style preset / palette / mood / tone (from the Style Bible)
3. **Locale & casting** — §5b, from the brief
4. **Face authority** — per character, with a reference photo ("match face & hair exactly")
5. **Location authority** — per matched location
6. **Scene brief + visual decision** — the beat's `text`/`visual` + the framing/blocking rules from §5a
7. **Negative constraints**, then the **style preset** block appended last

### 5d. Image model

[broll_generator.py:22-118](../backend/services/broll_generator.py#L22-L118):

1. **Vertex AI Imagen 3** (`imagen-3.0-generate-001`, aspect `9:16`) if a GCP project is set
2. else **OpenAI `gpt-image-1`** (`1024x1536`)
3. else a stub placeholder image

| Questionnaire answer | Effect on the image |
|---|---|
| **Archetype / beat type** | Framing, blocking, banned clichés |
| `region` / `locale` | Cultural setting of the scene |
| `regional_appearance`, `apparent_age`, `wardrobe` | How generated people look |
| `settings`, `signage`, `vehicles`, `food`, `architecture` | How the world looks |
| `visual_refs` + Style Bible | Palette, mood, overall visual system |

---

## 6. Storyboard → final video (assembly)

[assembly_a.py:79-222](../backend/services/assembly_a.py#L79-L222). For each beat: load the image (or a colour slate), apply a **Ken Burns** zoom/pan, scale the beat duration to fit the voiceover, and generate captions. Then concatenate, burn captions, mix voiceover + the archetype's music bed, and encode to MP4 (`libx264`).

Caption density and music are **also archetype-driven** ([archetypes.py](../backend/services/archetypes.py)): e.g. `educational` → dense karaoke captions + `subtle_bed.mp3`; `direct_ad` → fast karaoke captions + `driving.mp3`; `story` → block captions + `narrative.mp3`.

> Note: burning captions needs `libass`; the local dev ffmpeg may lack it, in which case captions are skipped gracefully.

---

## 7. The user flow in the UI

[ScriptGenerator.tsx](../frontend/components/studio/ScriptGenerator.tsx):

1. Enter the **idea** (+ optional audience/tone/duration override).
2. **Generate script** → `POST /api/script/{videoId}/generate` → returns the storyboard.
3. **Edit beats** (text / visual direction / reorder) — every edit auto-saves to `render_spec.script_draft` and rehydrates on remount.
4. **Generate images** → `POST /api/script/{videoId}/storyboard-images` → one still per beat.
5. **Render** → `POST /api/render/{videoId}/start` → final MP4.

---

## 8. File map

| Concern | File | Key lines |
|---|---|---|
| Pick pipeline | [CreateProjectModal.tsx](../frontend/components/projects/CreateProjectModal.tsx) | 14-29 |
| Questionnaire UI | [BriefWizard.tsx](../frontend/components/brief/BriefWizard.tsx) | 31-61 |
| Archetype registry | [archetypes.py](../backend/services/archetypes.py) | 71-188 |
| Brief data model | [project.py](../backend/models/project.py) | 188-218 |
| Brief API | [brief.py](../backend/api/brief.py) | 99-157 |
| Script prompt | [script.py](../backend/api/script.py) | 259-310 |
| Script models/fallback | [script.py](../backend/api/script.py) | 313-361 |
| Image prompt composer | [broll_prompt_composer.py](../backend/services/broll_prompt_composer.py) | 33-47, 100-263 |
| Image generation | [broll_generator.py](../backend/services/broll_generator.py) | 22-118 |
| Assembly | [assembly_a.py](../backend/services/assembly_a.py) | 79-222 |
| Render dispatch | [render.py](../backend/api/render.py) | 88-131 |
| Studio UI | [ScriptGenerator.tsx](../frontend/components/studio/ScriptGenerator.tsx) | — |
</content>
</invoke>
