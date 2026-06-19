Good. I now have a clear read on both. Here's the full UI system for Cue.

---

# Cue — UI Design System

## Design Philosophy

Cue sits at the intersection of three references:

**Riverside** — functional studio-grade layout. Clean left sidebar navigation, multi-panel workspace, progress-aware UI, confident use of white space. It feels like a professional tool, not a consumer app.

**Higgsfield** — cinematic dark aesthetic. Deep near-black backgrounds (`#0A0A0F`), glassy translucent cards with soft inner glow, neon-lit edge highlights, culture-native energy. It feels creative and premium without feeling corporate.

**Vercel** — typographic restraint and precision. Neutral blacks and whites, tight mono-spaced accents for technical data, zero decorative chrome, every element earns its place. It communicates seriousness and engineering confidence.

The synthesis: Cue is a dark, near-black interface that feels like a professional editing suite built by engineers who have taste. Not a content tool. Not a consumer app. A creative operating system.

---

## Colour System

```
Background base        #0A0A0F   — near-black, slightly blue-shifted (Higgsfield signature)
Surface / card         #111118   — one step lighter, for panels and cards
Elevated surface       #1A1A24   — timeline, active panels, hover states
Border subtle          #1E1E2E   — default borders, dividers
Border strong          #2E2E44   — active selection borders
Muted text             #6B6B8A   — labels, placeholders, secondary info
Body text              #B0B0CC   — paragraph text, descriptions
Primary text           #EEEEF5   — headings, active labels, white
Accent — electric blue #4D7CFE   — primary CTA, active states, progress (Cue brand)
Accent — violet        #7B5CF0   — Pipeline A (AI-generated), generation states
Accent — teal          #00D4A8   — Pipeline B (footage intelligence), analysis states
Accent — amber         #F5A524   — warnings, engagement score highlights
Destructive            #E5484D   — errors, delete actions
```

The accent blue `#4D7CFE` is Cue's primary identity colour — used on CTAs, active nav items, progress bars, and the wordmark. Violet and teal distinguish the two pipelines throughout the UI so users always know which mode they are in.

---

## Typography

```
Display / hero         Inter or Geist — 48–64px, weight 600, tight tracking -0.03em
Section headings       Inter — 24px, weight 500
UI labels              Inter — 13px, weight 500, uppercase tracking 0.06em
Body / description     Inter — 14–15px, weight 400, line-height 1.6
Mono / timestamps      Geist Mono — 12px, weight 400 — used for timecodes, file names, scores
```

Geist (Vercel's typeface) for mono elements gives it that engineering-grade credibility on timestamps, frame counts, engagement scores, and processing logs.

---

## Layout Structure

Cue has three distinct views:

**1. Dashboard / Home** — project management, recent videos, queue
**2. Studio / Editor** — the main 3-panel editing workspace
**3. Export / Publish** — format selection, platform targeting, scheduling

---

## Screen-by-Screen Description

### Home / Dashboard

Full-width dark shell (`#0A0A0F`). Fixed left sidebar 220px wide with the Cue wordmark at top, nav items below. Nav items: Home, Projects, Library (your repurpose footage store), Analytics, Settings. Active item has the electric blue left border accent and slightly lighter background.

Main content area opens with a large centered hero prompt: "What are you creating today?" with two option cards side by side — Pipeline A (violet accent border, "Generate from idea") and Pipeline B (teal accent border, "Upload footage"). Below this, a grid of recent projects in bento-style cards — each card shows a thumbnail, project name, platform target badges (IG / YT / TT), status pill, and last edited timestamp in mono type.

### Studio — Pipeline B (the complex one)

Three-panel layout:

**Left panel (280px)** — Source inspector. Shows the uploaded file: waveform visualisation in teal, transcript in a scrollable text block with speaker labels. Semantic segment markers appear as coloured pills on the waveform — green for high engagement score, amber for medium, grey for low. Clicking a segment jumps the playhead. At the bottom, file metadata in mono: duration, resolution, detected language, speaker count.

**Centre panel (flex)** — Preview and timeline. Top half is a vertical 9:16 phone frame preview of the current edit state (the output, not the input). Below it, a timeline with multiple tracks: Video track, B-roll track, Caption track, Audio/Music track, Zoom event markers. The timeline uses Cue's teal accent for Pipeline B selections. Cut points appear as thin vertical white lines. B-roll insertions appear as small violet blocks on the b-roll track. Zoom events are amber diamond markers on the video track.

**Right panel (300px)** — AI control panel. This is where the intelligence surfaces. Top section: "Cue's analysis" — shows the detected hook moment, total engagement score as a ring chart, flagged filler words count, suggested clip duration. Below: controls for each intelligence layer — toggle silence removal, toggle filler word cut, set target duration with a slider (15s / 30s / 60s / 90s), b-roll insertion mode (auto / manual / off), zoom sensitivity slider. At the bottom: a "Regenerate" button and a "Refine with prompt" text input where you can type "make the opening punchier" and Cue re-edits accordingly.

---

## Component Patterns

**Cards** — `#111118` background, `1px solid #1E1E2E` border, `border-radius: 12px`. On hover: border lifts to `#2E2E44`, no shadow (Vercel principle — no decorative shadow). Active/selected state: `1px solid #4D7CFE` with a very faint blue inner glow using `box-shadow: inset 0 0 0 1px #4D7CFE22`.

**Buttons — Primary CTA** — solid `#4D7CFE`, white text, `border-radius: 8px`, 40px height. On hover: `#3D6CEE`. Subtle `transform: scale(0.99)` on press.

**Buttons — Secondary** — transparent background, `1px solid #2E2E44`, `#B0B0CC` text. On hover: background lifts to `#1A1A24`.

**Buttons — Destructive** — transparent background, `1px solid #E5484D22`, `#E5484D` text. Hover fills to `#E5484D15`.

**Badges / Status pills** — `border-radius: 999px` (full pill). Processing: amber fill `#F5A52420` with amber text. Complete: teal fill `#00D4A820` with teal text. Error: red fill `#E5484D20` with red text. Pipeline indicator: violet for A, teal for B.

**Waveform / audio visualiser** — thin bars in `#2E2E44` default, lighting up in teal (`#00D4A8`) for Pipeline B as the playhead moves. Engagement hotspots pulse brighter.

**Engagement score ring** — circular progress in teal, number in the centre in white 24px Geist, label below in muted 12px. High score: teal. Medium: amber. Low: red.

**Timeline** — `#0D0D14` background. Track headers on the left in muted text. Clip blocks have rounded corners `rx: 4px`. Selected clip: blue outline. Cut markers: 1px white vertical lines with a small handle at the top for dragging.

**Processing state** — when Cue's AI is running, a thin progress bar appears at the top of the centre panel in electric blue, animated with a shimmer sweep. Below the preview, a small log in Geist Mono shows what is happening: `[00:01] Transcribing audio...` `[00:04] Running semantic analysis...` `[00:09] Scoring engagement...` — this is the Vercel deployment log aesthetic applied to video intelligence. It makes the AI feel transparent and trustworthy, not a black box.

---

## Prompts to Give to Claude

Below are copy-paste-ready prompts. Each one is scoped to a specific screen.

---

### Prompt 1 — Landing / Marketing Page

```
Design a dark SaaS landing page for an AI video creation tool called Cue. 

Background: #0A0A0F. Font: Inter. Accent colour: #4D7CFE (electric blue).

Layout:
- Fixed top nav: "Cue" wordmark left, nav links centre (Product / Pricing / Docs), two buttons right (Log in / Get started in blue)
- Hero section: centred, large headline "Your footage. Your idea. A reel in seconds." in white 56px weight 600, subheadline in #6B6B8A below, two CTA buttons side by side (primary blue "Start creating", secondary ghost "Watch demo")
- Below the hero: a large dark card showing a mock editor UI with a vertical phone preview frame showing a reel, a waveform strip below it with teal highlights, and AI processing log text in monospace on the right
- Feature bento grid: 6 cards in a 3x2 grid on #111118 background, each card has an icon, short label, and 1-line description. Topics: Script AI, Voice clone, B-roll generation, Auto captions, Beat sync, Multi-platform export
- Social proof strip: logos of platforms (IG, YT, TikTok, Spotify)
- CTA section at bottom: dark card with blue gradient top border, headline "Start creating with Cue", single email input + button

Style reference: Vercel + Higgsfield dark aesthetic. No gradients on backgrounds. No drop shadows. Thin 1px borders on cards. Tight typography. Engineering-grade precision. Premium, not flashy.
```

---

### Prompt 2 — Dashboard / Home Screen

```
Design a dark web app dashboard for Cue, an AI short-form video creation tool.

Colours: Background #0A0A0F, Surface #111118, Elevated #1A1A24, Border #1E1E2E, Text primary #EEEEF5, Text muted #6B6B8A, Accent blue #4D7CFE, Accent violet #7B5CF0, Accent teal #00D4A8.
Font: Inter for UI, Geist Mono for timestamps and codes.

Layout:
- Fixed left sidebar 220px: Cue logo top, nav links (Home, Projects, Library, Analytics, Settings) with icon + label, active state has blue left border accent and #1A1A24 background
- Top bar: search input, notification bell, user avatar
- Main content:
  - "New project" prompt card: full-width, two side-by-side options. Left: violet accent "Pipeline A — Generate from idea" with a pencil icon. Right: teal accent "Pipeline B — Upload footage" with an upload icon. Both on #111118 background with 1px border.
  - "Recent projects" heading below, then a 4-column bento grid of project cards. Each card: dark thumbnail area, project name in white 14px, platform badges (pill labels: IG / YT / TT), status pill, timestamp in Geist Mono 11px. Cards are #111118 with #1E1E2E border.
  - Right column (optional): quick stats — total videos created, hours saved, platform breakdown in small ring charts

Style: Vercel dashboard meets Higgsfield dark cinematic. Flat, no glow, no gradients. Every element precise and purposeful.
```

---

### Prompt 3 — Pipeline B Editor (Main Workspace)

```
Design the main editor screen for Cue's Pipeline B — footage intelligence mode.

Colours: #0A0A0F base, #111118 panels, #1A1A24 elevated, #1E1E2E borders, #EEEEF5 primary text, #6B6B8A muted, #4D7CFE blue, #00D4A8 teal (Pipeline B accent), #7B5CF0 violet, #F5A524 amber.

Three-panel layout, full viewport, no outer padding:

LEFT PANEL (280px, #111118):
- Header: "Source" label in uppercase muted 11px Geist Mono
- File info: filename, duration, resolution in muted mono text
- Waveform visualiser: tall thin-bar waveform in #2E2E44, teal highlights where engagement is high, amber for medium
- Segment list below waveform: each segment is a row with a coloured dot (teal/amber/grey for score), speaker label, start–end timecode in mono, short topic tag. Clicking a segment scrubs to that point.
- At bottom: Speaker count badge, detected language badge

CENTRE PANEL (flex):
- Top: vertical 9:16 phone frame preview, dark bezels, the current edited reel plays inside
- Below preview: multi-track timeline on #0D0D14 background
  - Tracks from top: Video, B-roll, Captions, Music
  - Clip blocks are rounded rectangles, teal for selected
  - Cut markers are thin white vertical lines
  - B-roll insertion blocks are violet with an image icon
  - Zoom event markers are small amber diamonds on the video track
  - Playhead is a thin blue vertical line with a small blue triangle handle at top

RIGHT PANEL (300px, #111118):
- Header: "Cue intelligence" label
- Engagement score: large ring chart in teal, score number centred, label below
- Hook detection: pill showing detected hook timestamp with a bookmark icon
- Controls section: toggle rows for Silence removal, Filler word cut, B-roll auto-insert — each with label left and toggle switch right
- Target duration: slider (15s / 30s / 60s / 90s) with current value displayed
- Zoom sensitivity: slider from subtle to aggressive
- Spacer
- "Regenerate edit" primary blue button full-width
- "Refine with prompt" ghost button below, clicking expands a text input
- At bottom: AI processing log in Geist Mono 11px, muted colour, showing steps like [00:01] Transcribing... [00:04] Analysing...

Style: Riverside's three-panel studio layout, Higgsfield's dark cinematic colour, Vercel's typographic precision. Thin borders everywhere. No drop shadows. Teal = Pipeline B throughout.
```

---

### Prompt 4 — Export and Publish Screen

```
Design the export and publish screen for Cue.

Same colour system: #0A0A0F background, #111118 cards, teal #00D4A8 and blue #4D7CFE accents. Inter + Geist Mono.

Layout — centred max-width 800px container:

- Heading: "Export your reel" in white 28px
- Platform format cards: horizontal row of 3 cards. Each card: platform logo icon, platform name, format spec (9:16 / 1:1 / 16:9), duration info, toggle switch to include/exclude. Active cards have blue border. Cards are #111118 with #1E1E2E border.
- Quality settings: two inline selects — Resolution (1080p / 4K) and Frame rate (24fps / 30fps / 60fps)
- Caption settings: toggle burn captions, caption style selector (4 style thumbnails: Karaoke / Pop-on / Cinematic / Minimal)
- Watermark toggle: off by default
- Publish section: three platform connect cards — Instagram, YouTube, TikTok — each with connect button if not connected, or green "connected" badge if linked. Below, an optional "Schedule" row with a date/time picker.
- Export button: large full-width primary blue "Export & publish"
- Below button: estimated render time in Geist Mono muted text

Style: clean, decision-focused. User is at the end of the flow — no distractions, just clear choices and a strong CTA.
```

---

## One-Line Design Rule for Cue

Every screen should feel like it was designed by someone who edits film for a living and learned to code. Dark, precise, deliberate, cinematic — with just enough colour to tell you where to look.