# Cue — Full Product Document

## What is Cue?

Cue is an AI-powered short-form video creation system built for creators, podcasters, brands, and agencies. It takes either raw ideas or existing footage and turns them into platform-ready Reels, Shorts, and TikToks — with minimal manual editing. The name reflects what it does: it gives the creative process its cue, knowing exactly when to cut, when to insert a visual, when to zoom, when the music should hit.

Cue is not a template tool. It understands context. It reads what is being said, scores what is worth keeping, generates visuals that match the meaning, and assembles an edit that feels intentional — not machine-made.

---

## The Core Idea

Most video editing tools make editing faster. Cue makes editing unnecessary. You either describe what you want, or you upload what you have — and Cue handles the rest. The human stays in the loop to review and refine, but the heavy lifting — transcription, scene analysis, cut decisions, b-roll generation, caption styling, music sync, platform formatting — is done by the system.

---

## Two Pipelines

### Pipeline A — Text to Video (AI-Generated)

You start with nothing but an idea, a topic, or a script. Cue builds the entire video from scratch.

The flow: you type a prompt or paste a script → Cue generates a structured script with a hook, body, and CTA → selects tone (educational, comedic, emotional, sales) → synthesises a voice-over using TTS or your cloned voice → generates AI images and video clips per scene based on what is being said → auto-assembles with transitions and pacing → burns in animated captions → syncs music to the edit → exports in the right format per platform.

Best for: solo creators with no footage, brands running high-frequency content, faceless channels, educational content, product explainers.

### Pipeline B — Upload to Reel (Footage Intelligence)

You upload a raw video, podcast recording, interview, or long-form content. Cue reads it, understands it, and builds the best short from it.

The flow: you upload the file → Cue transcribes and performs semantic scene analysis → detects the strongest hook moment in the footage → identifies natural cut points based on silence, speech energy, topic shifts, and beat → understands the context of what is being said at each moment → generates or retrieves contextually grounded b-roll images and clips and inserts them at the right timestamps → applies zoom and punch-in at points of emphasis → scores every segment for engagement potential → selects the best clips, merges them, and delivers a finished edit.

Best for: podcasters, educators, YouTubers, interview shows, coaches, brands repurposing long-form content.

---

## Pipeline B — Deep Architecture

This is the harder and more defensible pipeline. It has six layers of intelligence working in sequence.

**Layer 1 — Ingest and Transcription**
The uploaded file is split into audio and video tracks. The audio goes through a speech-to-text model (Whisper large-v3 or AssemblyAI) producing a word-level transcript with timestamps accurate to 50ms. Speaker diarisation separates multiple voices. Language is auto-detected. The video frames are extracted at 1fps for scene analysis.

**Layer 2 — Semantic Understanding**
This is where Cue actually reads the content. A large language model processes the full transcript and segments it into semantic chunks — each chunk representing one coherent idea or topic. Each chunk gets tagged: is it a story, a stat, a joke, a lesson, a transition, a CTA? The model also extracts named entities, emotional tone per segment, and topic keywords. This semantic map is what drives everything downstream.

**Layer 3 — Engagement Scoring**
Each semantic chunk gets scored across multiple signals. Speech energy (volume, pace, variation) from the audio waveform. Topic novelty — how different is this from what came before. Emotional signal — does the tone shift here, does something funny or surprising happen. Visual change rate — how much is the frame changing during this segment. Filler word density — how clean is the speech. Silence gaps — natural cut opportunities. The output is a scored timeline where every second of footage has an engagement probability attached to it. The system uses this to select the best 60–90 seconds automatically.

**Layer 4 — Cut Intelligence**
Cue does not cut randomly. It cuts on breath pauses, natural sentence endings, beat drops in the music track, topic transitions, and high-energy peaks. It also applies jump cut smoothing — when two cuts of the same speaker are adjacent, it slightly zooms one side to disguise the continuity break. Silence removal strips dead air. Filler words ("um", "uh", "you know", "like") are optionally removed with cross-fade smoothing so the edit sounds natural.

**Layer 5 — Visual Intelligence and B-roll Generation**
For every semantic chunk in the selected edit, Cue decides whether to show the original footage or insert a visual. If the speaker says "revenue grew 40% last quarter", Cue does not insert a random office stock clip — it generates or retrieves a chart, a growth visual, something semantically grounded to what was said. This is driven by a combination of the semantic tags from Layer 2 and a retrieval + generation system: first check a curated stock library with semantic search (via CLIP embeddings), and if nothing matches well enough, generate an image using Flux or a similar text-to-image model using the sentence as the prompt. Zoom and punch-in are applied at emphasis words — detected by audio pitch spikes and the LLM's entity tagging. Ken Burns motion is applied to static images so they feel alive.

**Layer 6 — Assembly and Output**
The selected clips, b-roll inserts, zoom events, and silence-trimmed segments are assembled on a timeline. Captions are generated at word level and styled per the creator's brand kit. A music track is selected by mood matching to the dominant tone of the content and auto-ducked under the speech. The final edit is rendered and exported in three formats simultaneously: 9:16 for Reels and TikTok, 1:1 for feed posts, 16:9 for YouTube. Platform-specific safe zones, caption densities, and duration targets are applied per export.

---

## Full Feature Set

### Script and Content
- AI script generation with hook, body, CTA structure
- Tone modes: educational, comedic, emotional, storytelling, sales
- Custom script paste-in with Cue taking over from there
- Hook variant generation — 3 different opening lines, pick the strongest
- Filler word detection and optional removal
- Topic segmentation and semantic tagging of uploaded content

### Voice and Audio
- Text-to-speech voice-over with emotion and pace control
- Voice cloning from a 30-second sample
- Multi-language voice-over output
- Background noise removal and audio clean-up on uploaded files
- Speaker diarisation for multi-person recordings
- Music selection by mood with auto-ducking under speech
- Beat detection and beat-matched cut timing
- Custom music upload with rights confirmation

### Visual and Editing
- AI image generation for b-roll using scene context
- Semantic stock retrieval using CLIP embeddings
- Context-aware b-roll insertion — matched to what is being said
- Zoom and punch-in at emphasis points
- Ken Burns motion on static images
- Jump cut smoothing with subtle zoom disguise
- Silence and dead air removal
- Transition selection matched to pacing and content tone
- Green screen and background removal
- Text overlay and kinetic hook animations
- Lower thirds for speaker names and titles
- Stat and quote callout cards mid-video

### Captions and Subtitles
- Word-level auto-captions with precise timing
- Animated styles: karaoke highlight, pop-on, cinematic fade
- 50-plus language support
- Font, colour, and position branding
- Emoji insertion at relevant moments (optional)
- Caption safety zone compliance per platform

### Output and Distribution
- 9:16, 1:1, and 16:9 simultaneous exports
- Platform-aware formatting: IG Reels, YouTube Shorts, TikTok
- Safe zone and caption density per platform
- Direct publish to Instagram, YouTube, TikTok (with API integration)
- Optimal posting time suggestions per niche and platform
- Batch processing: upload 10 episodes, get 10 reels

### Brand and Personalisation
- Brand kit: logo, fonts, colours, caption style
- Creator voice memory — Cue learns your hook structure, caption tone, visual style, and pacing over time
- Style presets: save and reuse editing profiles
- Template creation from your own past edits

### Collaboration and Workflow
- Draft sharing with team members
- Frame-level commenting and annotation
- Approval and review workflow
- Role-based access: editor, reviewer, publisher
- Version history with non-destructive editing

### Analytics and Feedback Loop
- Connect to Instagram, YouTube, and TikTok analytics APIs
- View per-video performance: watch time, drop-off points, engagement
- Correlate edit decisions with performance data
- Hook performance tracking across videos
- Cue suggests re-cuts based on what the data shows
- A/B hook testing: generate two openings, post both, track winner

---

## Intelligence Layer — Models and Logic

**Transcription:** Whisper large-v3 (open source, self-hosted for speed) or AssemblyAI API for managed, with speaker diarisation. Word-level timestamps at 50ms precision.

**Semantic analysis:** A fine-tuned or prompted LLM (Claude or GPT-4o class) reads the full transcript and segments it into chunks, assigns topic tags, emotional tone, entity labels, and engagement signals.

**Engagement scoring:** A custom-trained classifier built on top of audio features (RMS energy, pitch variance, speech rate) combined with semantic signals from the LLM. Trained on viral short-form content to learn what patterns predict high watch time.

**Visual retrieval:** CLIP embeddings used to semantically search a curated stock library. Query is the current sentence or topic chunk. Top-k matches returned, scored for relevance, best one selected or rejected in favour of generation.

**B-roll generation:** Flux.1 or Stable Diffusion XL for image generation. Runway Gen-3 or Kling for short video clip generation from text. The prompt is derived from the semantic chunk + a visual style token from the brand kit.

**Beat detection:** Librosa (Python library) for BPM extraction and beat timestamp generation. Cut events snap to the nearest beat within a 200ms window.

**Music mood matching:** A CLAP (Contrastive Language-Audio Pretraining) model embeds the content's emotional tone and retrieves the best-matching track from the royalty-free library.

**Voice cloning:** ElevenLabs API or Tortoise TTS open source. 30 seconds of sample audio is enough for a usable clone.

**Platform intelligence:** A rule engine with per-platform parameters: IG Reels prefers 7-second hooks, 15–30 second sweet spot with 60–90 for explore; YouTube Shorts rewards completion rate so the ending needs to be strong; TikTok's algorithm favours native-feeling raw aesthetic over polished production.

---

## What Else Can Be Added

**Trend intelligence:** Cue monitors trending audio, hooks, and formats on each platform in real time. Before you create, it shows you what is working this week in your niche — and can generate a script or remix your footage to match the trend format.

**Talking head enhancement:** AI-driven framing adjustment so the speaker is always centred even if the original footage is badly composed. Eye contact correction using subtle facial animation so the speaker appears to look into the camera even when reading from a script.

**Emotion-driven editing:** Sentiment analysis tracks the emotional arc of the content — when the speaker gets excited, the cuts get faster; when they slow down for a serious point, the edit breathes. The pacing is emotionally intelligent, not just beat-matched.

**Storyboard mode:** Before generating the video, Cue shows you a storyboard — each scene represented as a frame with the planned visual, caption, and b-roll decision. You approve or swap before rendering.

**Podcast clip mode:** Dedicated mode for long podcast episodes. Upload a 2-hour episode, Cue identifies the 5 best clips, generates a reel for each, and queues them as a week's worth of content.

**Repurpose library:** Every piece of footage you upload is indexed and stored. When you create a new video, Cue suggests relevant clips from your own past uploads — building a personal stock library from your own work.

**Multilingual dubbing:** After the edit is done, Cue translates the audio into a target language and generates a dubbed voice-over with lip-sync approximation. This is the natural bridge between Cue and your TrillBar product — the same pipeline, productised for a different customer.

**Watermark and piracy detection:** Flag when your Cue-created content gets reposted without credit, and optionally embed an invisible watermark in every export. Another natural connection to your Pirate0 work.

**Creator analytics dashboard:** Aggregate performance across all videos and all platforms in one view. Track which hook styles work best for your audience, which b-roll types increase watch time, and what video lengths perform best on each platform.

**AI director mode:** Instead of just assembling the best clips, Cue acts as a director — it rewrites a weak hook before generating, suggests a different structure if the content is too slow to open, and flags when the ending is too abrupt. It gives creative notes, not just a rendered file.

---

## Who Cue is For

Solo creators who want to produce daily content without spending hours editing. Podcasters who want to turn every episode into a week of short-form clips automatically. Agencies managing 10 or 20 client accounts who need batch processing and approval workflows. Brands that need consistent, on-brand video output without a full video production team. Educators and coaches who speak well but do not edit. YouTubers who want to repurpose long-form content into Shorts without re-filming anything.

---

## What Makes Cue Different

Every other tool either makes editing faster or handles one piece of the pipeline. CapCut gives you templates. OpusClip clips your long video. Descript lets you edit via transcript. None of them understand what you are saying and make creative decisions based on that understanding. Cue does. The b-roll is not random — it matches the sentence. The cut is not arbitrary — it lands on a breath pause and a beat simultaneously. The zoom is not decorative — it fires when you say the most important word. That is the difference: Cue has editorial intelligence, not just editing tools.