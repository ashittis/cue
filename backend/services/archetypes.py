"""
Content Archetype registry — the configuration layer that sits ABOVE both pipelines.

An archetype is a configuration profile that sets hook logic, structure, CTA, cut
rhythm, music register, b-roll strategy, caption density, duration, and default
intensity. Both pipelines read it so an ad cuts like an ad and a podcast clip cuts
like a podcast clip. Mirrors the static-dict pattern of services/style_presets.py.

This module is the SINGLE SOURCE OF TRUTH for:
  - the canonical "beat" vocabulary (reconciles the 3 conflicting segment_type
    vocabularies in the codebase — see CANONICAL_BEATS / beat_to_framing),
  - the adaptive intake form (intake_fields per archetype),
  - what "best" means for footage selection (scoring_weights),
  - resolvers from abstract registry values to what render.py / ass_captions.py need.
"""

from __future__ import annotations

from typing import Optional

ARCHETYPES_VERSION = 1

DEFAULT_ARCHETYPE = "brand_marketing"

# ── Canonical beat vocabulary ─────────────────────────────────────────────────
# One taxonomy that both intelligence labelling and the b-roll composer map onto.
# Archetype `structure` lists are drawn from this set.
CANONICAL_BEATS = [
    "hook",        # pattern-interrupt / scroll-stopper
    "problem",     # the pain (ads)
    "solution",    # the answer / product
    "proof",       # evidence, results, testimonial
    "offer",       # the deal (ads)
    "value",       # value prop / story value (marketing)
    "brand",       # brand moment
    "teach",       # a teaching step (educational)
    "recap",       # summary
    "escalation",  # rising action (story)
    "payoff",      # the punchline / resolution (story)
    "claim",       # the testimonial claim/result
    "moment",      # a self-contained idea (podcast clip)
    "cta",         # call to action
    "transition",  # connective tissue
    "filler",      # low-value, droppable
]

# Canonical beat → the b-roll composer's framing buckets
# (broll_prompt_composer keys on: hook | cta | story | bridge | broll).
_BEAT_TO_FRAMING = {
    "hook": "hook",
    "cta": "cta",
    "offer": "cta",
    "problem": "story",
    "solution": "story",
    "proof": "story",
    "value": "story",
    "brand": "story",
    "teach": "story",
    "escalation": "story",
    "payoff": "story",
    "claim": "story",
    "moment": "story",
    "recap": "bridge",
    "transition": "bridge",
    "filler": "broll",
}


# ── The registry ──────────────────────────────────────────────────────────────
# Every entry must carry enough to drive BOTH the adaptive form AND both pipelines.
ARCHETYPES: dict[str, dict] = {
    "direct_ad": {
        "label": "Direct Ad / Performance",
        "summary": "Cold-opens on the problem or product and drives to an offer. No creator hook.",
        "hook": "none",
        "structure": ["problem", "solution", "proof", "offer", "cta"],
        "cta": "hard",
        "cut_rhythm": "fast",
        "default_pacing": "fast",
        "default_intensity": 0.85,
        "music_register": "driving",
        "broll_strategy": "product_feature",
        "caption_density": "high",
        "duration_range": [15, 30],
        "style_preset": "product",
        "intake_fields": ["product", "offer", "cta", "mandatory_claims", "banned_words"],
        "scoring_weights": {
            "product_moment": 1.0, "engagement": 0.5, "energy": 0.5,
            "structure_match": 0.6, "beat_match": 0.4,
        },
    },
    "brand_marketing": {
        "label": "Brand / Marketing",
        "summary": "Soft hook into value/story, lands the brand, closes with a soft CTA.",
        "hook": "soft",
        "structure": ["hook", "value", "brand", "cta"],
        "cta": "soft",
        "cut_rhythm": "medium",
        "default_pacing": "standard",
        "default_intensity": 0.5,
        "music_register": "mood",
        "broll_strategy": "lifestyle",
        "caption_density": "med_high",
        "duration_range": [20, 45],
        "style_preset": "lifestyle",
        "intake_fields": ["core_message", "brand_voice", "cta", "visual_refs"],
        "scoring_weights": {
            "engagement": 0.6, "semantic_density": 0.4,
            "structure_match": 0.5, "energy": 0.3,
        },
    },
    "educational": {
        "label": "Educational / Explainer",
        "summary": "Hook, then teach in steps, recap, soft CTA. Breathing pace, dense captions.",
        "hook": "standard",
        "structure": ["hook", "teach", "recap", "cta"],
        "cta": "soft",
        "cut_rhythm": "steady",
        "default_pacing": "calm",
        "default_intensity": 0.3,
        "music_register": "subtle_bed",
        "broll_strategy": "illustrative",
        "caption_density": "very_high",
        "duration_range": [30, 60],
        "style_preset": "editorial",
        "intake_fields": ["teaching_points", "core_message", "visual_refs"],
        "scoring_weights": {
            "semantic_density": 1.0, "engagement": 0.5, "structure_match": 0.6,
        },
    },
    "story": {
        "label": "Entertainment / Story",
        "summary": "Strong hook, escalation, payoff. Emotional, dynamic cutting.",
        "hook": "strong",
        "structure": ["hook", "escalation", "payoff"],
        "cta": "follow",
        "cut_rhythm": "dynamic",
        "default_pacing": "fast",
        "default_intensity": 0.7,
        "music_register": "narrative",
        "broll_strategy": "cinematic",
        "caption_density": "med",
        "duration_range": [20, 60],
        "style_preset": "cinematic",
        "intake_fields": ["story_premise", "emotional_register", "visual_refs"],
        "scoring_weights": {
            "engagement": 0.7, "energy": 0.6, "emotion": 0.5, "structure_match": 0.4,
        },
    },
    "podcast_clip": {
        "label": "Podcast / Talking-head clip",
        "summary": "The hook is DISCOVERED in the footage — finds the best self-contained moment.",
        "hook": "discovered",
        "structure": ["moment"],
        "cta": "soft",
        "cut_rhythm": "punch_in",
        "default_pacing": "standard",
        "default_intensity": 0.4,
        "music_register": "light_bed",
        "broll_strategy": "illustrative_insert",
        "caption_density": "high",
        "duration_range": [30, 90],
        "style_preset": "documentary",
        "intake_fields": ["topic_focus"],
        "scoring_weights": {
            "self_contained": 1.0, "semantic_density": 0.7, "engagement": 0.6,
        },
    },
    "testimonial": {
        "label": "Testimonial / UGC",
        "summary": "Leads with the claim/result, then story, then proof. Native, unpolished.",
        "hook": "standard",
        "structure": ["claim", "story", "proof"],
        "cta": "soft",
        "cut_rhythm": "native",
        "default_pacing": "standard",
        "default_intensity": 0.35,
        "music_register": "minimal",
        "broll_strategy": "authentic",
        "caption_density": "high",
        "duration_range": [15, 40],
        "style_preset": "documentary",
        "intake_fields": ["claim", "product", "core_message"],
        "scoring_weights": {
            "claim_strength": 1.0, "engagement": 0.6, "semantic_density": 0.4,
        },
    },
    # ── Pipeline C (Sequence) use-cases ────────────────────────────────────────
    # Each is a "discover the best self-contained moments in long-form footage"
    # profile (hook is DISCOVERED, structure is a single self-contained moment).
    # They differ in clip length, scoring emphasis, and caption density so an
    # interview clips differently from a webinar. `podcast_clip` (above) is the
    # sixth use-case and is reused as-is. SEQUENCE_USE_CASES lists the picker set.
    "interview": {
        "label": "Interview",
        "summary": "Finds the sharpest answers and exchanges — a question landed, a strong reply.",
        "hook": "discovered",
        "structure": ["moment"],
        "cta": "soft",
        "cut_rhythm": "punch_in",
        "default_pacing": "standard",
        "default_intensity": 0.45,
        "music_register": "light_bed",
        "broll_strategy": "illustrative_insert",
        "caption_density": "high",
        "duration_range": [25, 75],
        "style_preset": "documentary",
        "intake_fields": ["topic_focus"],
        "scoring_weights": {"self_contained": 1.0, "engagement": 0.7, "semantic_density": 0.6},
    },
    "webinar": {
        "label": "Webinar / Talk",
        "summary": "Finds the teachable nuggets — a crisp insight or framework worth lifting out.",
        "hook": "discovered",
        "structure": ["moment"],
        "cta": "soft",
        "cut_rhythm": "punch_in",
        "default_pacing": "calm",
        "default_intensity": 0.3,
        "music_register": "subtle_bed",
        "broll_strategy": "illustrative",
        "caption_density": "very_high",
        "duration_range": [30, 90],
        "style_preset": "editorial",
        "intake_fields": ["topic_focus"],
        "scoring_weights": {"semantic_density": 1.0, "self_contained": 0.8, "engagement": 0.5},
    },
    "vlog": {
        "label": "Vlog / Lifestyle",
        "summary": "Finds the high-energy or emotional beats — the moments that pop on the feed.",
        "hook": "discovered",
        "structure": ["moment"],
        "cta": "follow",
        "cut_rhythm": "dynamic",
        "default_pacing": "fast",
        "default_intensity": 0.6,
        "music_register": "narrative",
        "broll_strategy": "cinematic",
        "caption_density": "med",
        "duration_range": [15, 45],
        "style_preset": "cinematic",
        "intake_fields": ["topic_focus"],
        "scoring_weights": {"engagement": 1.0, "emotion": 0.6, "self_contained": 0.6},
    },
    "talking_head": {
        "label": "Talking-head",
        "summary": "Finds the single best take to camera — the most quotable, self-contained line.",
        "hook": "discovered",
        "structure": ["moment"],
        "cta": "soft",
        "cut_rhythm": "punch_in",
        "default_pacing": "standard",
        "default_intensity": 0.45,
        "music_register": "light_bed",
        "broll_strategy": "illustrative_insert",
        "caption_density": "high",
        "duration_range": [15, 60],
        "style_preset": "documentary",
        "intake_fields": ["topic_focus"],
        "scoring_weights": {"self_contained": 1.0, "engagement": 0.6, "semantic_density": 0.6},
    },
    "product_demo": {
        "label": "Product Demo",
        "summary": "Finds the standout feature moments — a wow result or a clear before/after.",
        "hook": "discovered",
        "structure": ["moment"],
        "cta": "soft",
        "cut_rhythm": "fast",
        "default_pacing": "fast",
        "default_intensity": 0.6,
        "music_register": "driving",
        "broll_strategy": "product_feature",
        "caption_density": "high",
        "duration_range": [15, 45],
        "style_preset": "product",
        "intake_fields": ["product", "topic_focus"],
        "scoring_weights": {"product_moment": 1.0, "self_contained": 0.7, "engagement": 0.6},
    },
}

# The Sequence (Pipeline C) use-case picker — keys into ARCHETYPES above. These
# are the only archetypes offered for source_mode == "sequence".
SEQUENCE_USE_CASES = [
    "podcast_clip", "interview", "webinar", "vlog", "talking_head", "product_demo",
]

# Extra intake fields contributed by the source shape (Pipeline B), per v2:
# "Pick assemble (montage) and it asks for the occasion and the music vibe."
SOURCE_MODE_FIELDS = {
    "generate": [],
    # Cinematic is generate-family (idea → narrative → scenes → shots → video);
    # same intake as generate, just a richer downstream pipeline.
    "cinematic": [],
    "mine": ["topic_focus"],
    "assemble": ["occasion", "music_vibe"],
    # Sequence asks which use-case so discovery can tune length + scoring, plus a
    # focus to bias what counts as a clip-worthy moment.
    "sequence": ["topic_focus"],
}

# caption_density → (ass_captions style, words-per-line)
_CAPTION_DENSITY = {
    "very_high": ("karaoke", 3),
    "high": ("karaoke", 4),
    "med_high": ("block", 5),
    "med": ("block", 6),
}

# music_register → a library filename (resolved against UPLOAD_DIR/music at runtime).
# Files may not exist yet; resolve_music() returns None gracefully when absent so
# render.py simply skips music (it already gates on os.path.exists).
_MUSIC_LIBRARY = {
    "driving": "driving.mp3",
    "mood": "mood.mp3",
    "subtle_bed": "subtle_bed.mp3",
    "narrative": "narrative.mp3",
    "light_bed": "light_bed.mp3",
    "minimal": "minimal.mp3",
}

# Accepted render platform keys (must match render.py PLATFORM_SPECS).
_PLATFORM_ALIASES = {
    "reels": "instagram_reels", "instagram": "instagram_reels", "instagram_reels": "instagram_reels",
    "ig": "instagram_reels", "shorts": "youtube_shorts", "youtube_shorts": "youtube_shorts",
    "youtube": "youtube_shorts", "yt": "youtube_shorts", "tiktok": "tiktok", "tt": "tiktok",
    "twitter": "twitter", "x": "twitter",
}


# ── Accessors ─────────────────────────────────────────────────────────────────

def get_archetype(key: Optional[str]) -> dict:
    """Return the archetype profile, falling back to the default."""
    return ARCHETYPES.get((key or "").strip().lower(), ARCHETYPES[DEFAULT_ARCHETYPE])


def list_archetypes() -> list[dict]:
    """Full registry as a list (for GET /api/archetypes — drives the adaptive form)."""
    return [{"key": k, **v} for k, v in ARCHETYPES.items()]


def canonical_beats() -> list[str]:
    return list(CANONICAL_BEATS)


def beat_to_framing(beat: Optional[str]) -> str:
    """Map a canonical beat to the b-roll composer's framing bucket."""
    return _BEAT_TO_FRAMING.get((beat or "").strip().lower(), "broll")


def structure(key: Optional[str]) -> list[str]:
    return list(get_archetype(key).get("structure", []))


def beat_bounds(key: Optional[str]) -> tuple[int, int]:
    """How many storyboard beats this archetype may produce — a range, not a fixed
    count, so the LLM can split a stage that needs room or drop one that doesn't apply
    instead of forcing the same skeleton every generation. Honours an explicit
    `beat_range` on the archetype; otherwise derives (len(structure), len+2)."""
    a = get_archetype(key)
    rng = a.get("beat_range")
    if isinstance(rng, (list, tuple)) and len(rng) == 2:
        lo, hi = int(rng[0]), int(rng[1])
    else:
        n = max(1, len(a.get("structure", [])) or 1)
        lo, hi = n, n + 2
    lo = max(1, lo)
    return lo, max(lo, hi)


def scoring_weights(key: Optional[str]) -> dict:
    return dict(get_archetype(key).get("scoring_weights", {}))


def intake_fields(key: Optional[str], source_mode: Optional[str] = None) -> list[str]:
    """Adaptive-form fields for an archetype, plus any source-mode extras."""
    fields = list(get_archetype(key).get("intake_fields", []))
    for extra in SOURCE_MODE_FIELDS.get((source_mode or "").strip().lower(), []):
        if extra not in fields:
            fields.append(extra)
    return fields


def resolve_intensity(archetype: Optional[str], brief_intensity: Optional[float]) -> float:
    """Brief override wins; else the archetype default."""
    if brief_intensity is not None:
        return max(0.0, min(1.0, float(brief_intensity)))
    return float(get_archetype(archetype).get("default_intensity", 0.5))


def resolve_caption(key: Optional[str]) -> tuple[str, int]:
    """caption_density → (style, words_per_line) for ass_captions."""
    density = get_archetype(key).get("caption_density", "high")
    return _CAPTION_DENSITY.get(density, ("karaoke", 4))


def resolve_music_filename(register: Optional[str]) -> Optional[str]:
    """music_register → bare library filename (None if unknown). Caller joins to UPLOAD_DIR/music."""
    return _MUSIC_LIBRARY.get((register or "").strip().lower())


def resolve_platform(name: Optional[str]) -> str:
    """Normalise a brief platform string to a render PLATFORM_SPECS key."""
    return _PLATFORM_ALIASES.get((name or "").strip().lower(), "instagram_reels")


def default_style_preset(key: Optional[str]) -> str:
    return get_archetype(key).get("style_preset", "cinematic")


def sequence_use_cases() -> list[dict]:
    """The Sequence (Pipeline C) use-case picker set — drives the intake form."""
    return [{"key": k, **ARCHETYPES[k]} for k in SEQUENCE_USE_CASES if k in ARCHETYPES]


def duration_range(key: Optional[str]) -> tuple[int, int]:
    """Per-archetype clip-length window (seconds) used by clip discovery to size
    each moment. Falls back to a sensible short-form range."""
    rng = get_archetype(key).get("duration_range")
    if isinstance(rng, (list, tuple)) and len(rng) == 2:
        return int(rng[0]), int(rng[1])
    return 15, 60
