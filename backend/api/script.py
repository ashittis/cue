import uuid
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from db.database import get_db
from models.project import (
    ProjectVideo, CreativeBrief,
    BibleCharacter, BibleLocation, BibleProp,
)
from api._bible_loader import fetch_bible, fetch_brief
from services import archetypes
from services.cast_extractor import extract_entities
from utils.config import settings

router = APIRouter(prefix="/script", tags=["script"])


class ScriptRequest(BaseModel):
    idea: str
    target_audience: str = ""
    tone: str = "engaging"
    duration_seconds: int = 60
    hook_variants: int = 1
    archetype: str | None = None  # per-call override; else the project brief's archetype
    delivery_mode: str | None = None  # per-call override; else the brief's output.delivery_mode


class ScriptOut(BaseModel):
    hook_variants: list[str]
    body: str
    cta: str
    full_script: str
    storyboard: list[dict]


STUB_SCRIPT = ScriptOut(
    hook_variants=[
        "Did you know most people get this completely wrong? Here's the truth…",
        "I tried every method out there. This is the only one that actually works.",
        "Stop scrolling. This will save you hours of wasted time.",
    ],
    body="Main content goes here. This is where you explain your key message with storytelling, proof, and value. Keep each beat to 5-8 seconds for maximum retention.",
    cta="Follow for more tips like this. Drop a comment if this helped you.",
    full_script="[Hook] Did you know most people get this completely wrong?\n\n[Body] Main content goes here…\n\n[CTA] Follow for more tips like this.",
    storyboard=[
        {"beat": "hook", "text": "Did you know most people get this completely wrong?", "visual": "Close-up face, surprised expression", "duration": 3},
        {"beat": "problem", "text": "Most people do X, but that causes Y.", "visual": "B-roll: person struggling", "duration": 8},
        {"beat": "solution", "text": "The real answer is Z.", "visual": "Product/demonstration shot", "duration": 12},
        {"beat": "proof", "text": "Here's why this works…", "visual": "Graph, testimonial, or result", "duration": 10},
        {"beat": "cta", "text": "Follow for more tips like this.", "visual": "Profile face, direct to camera", "duration": 5},
    ],
)


@router.post("/{video_id}/generate")
async def generate_script(
    video_id: uuid.UUID,
    body: ScriptRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    body.hook_variants = 1  # always generate exactly one best hook

    # Load the project's brief so the script is archetype + audience aware.
    brief_res = await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == video.project_id))
    brief = brief_res.scalar_one_or_none()
    archetype = body.archetype or (brief.archetype if brief else None) or "brand_marketing"
    ctx = _brief_context(brief, body)

    gcp_project = settings.GOOGLE_CLOUD_PROJECT
    openai_key = settings.OPENAI_API_KEY

    script = None
    errors: list[str] = []

    if gcp_project:
        try:
            script = await _generate_with_gemini(body, archetype, ctx)
        except Exception as e:
            logger.warning("Gemini failed, falling back to GPT: %s", e)
            errors.append(f"Gemini: {e}")

    if script is None and openai_key:
        try:
            script = await _generate_with_gpt(body, openai_key, archetype, ctx)
        except Exception as e:
            logger.error("GPT failed: %s", e, exc_info=True)
            errors.append(f"GPT: {e}")

    if script is None:
        # Archetype-aware stub fallback (no providers / all failed) — still shaped
        # by the archetype structure so the edit reads like its archetype.
        if errors:
            logger.warning("Script providers failed (%s); using archetype stub", "; ".join(errors))
        script = _archetype_stub(archetype, ctx, body)

    # Store render_spec with script data + the archetype it was shaped for
    video.render_spec = {
        **(video.render_spec or {}),
        "script": script.model_dump(),
        "script_archetype": archetype,
        "delivery_mode": ctx["delivery_mode"],
    }
    await db.commit()

    return script


class NarrativeRequest(BaseModel):
    idea: str
    archetype: str | None = None  # per-call override; else the brief's archetype
    target_duration: int | None = None  # else brief output.duration_target, else 45


@router.post("/{video_id}/narrative")
async def generate_narrative(
    video_id: uuid.UUID,
    body: NarrativeRequest,
    db: AsyncSession = Depends(get_db),
):
    """Cinematic pipeline (Phase 1): expand the raw idea into a narrative spec
    (theme / genre / logline / emotional arc / structure) BEFORE the script, so the
    downstream script + scene + shot stages reason from an explicit story. Stored at
    render_spec['narrative']. Purely additive — the legacy 'generate' path never
    calls this, so it cannot affect existing renders."""
    from services.narrative_agent import expand_narrative

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    brief = await fetch_brief(video.project_id, db)
    rs = video.render_spec or {}
    archetype = (body.archetype or rs.get("script_archetype")
                 or (brief.archetype if brief else None) or "brand_marketing")
    target = (body.target_duration
              or ((brief.output or {}).get("duration_target") if brief else None) or 45)

    narrative = await expand_narrative(body.idea, brief, archetype, int(target))

    video.render_spec = {**rs, "narrative": narrative}
    await db.commit()
    return narrative


class AnalyseClipRequest(BaseModel):
    # Optional window override; otherwise the clip's own clip_meta {start,end} is used.
    start: float | None = None
    end: float | None = None
    archetype: str | None = None


@router.post("/{video_id}/analyse-clip")
async def analyse_clip(
    video_id: uuid.UUID,
    body: AnalyseClipRequest,
    db: AsyncSession = Depends(get_db),
):
    """Pipeline B: watch the selected clip with Gemini, transcribe it, and turn it
    into an archetype-shaped storyboard grounded in what's actually said and shown.
    Writes the result into render_spec.script so extract-cast / storyboard-images run
    against it unchanged — the user then clicks Generate Images."""
    from services.clip_understanding import analyse_clip_window

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if not video.source_file_path:
        raise HTTPException(status_code=400, detail="Clip has no source video")

    # Resolve the clip window: explicit body override → clip_meta → whole video.
    meta = video.clip_meta or {}
    start = body.start if body.start is not None else float(meta.get("start", 0) or 0)
    end = body.end if body.end is not None else float(meta.get("end", 0) or 0)
    if end <= start:
        raise HTTPException(status_code=400, detail="Clip window unknown (no start/end)")

    brief = await fetch_brief(video.project_id, db)
    archetype = (body.archetype or (meta.get("use_case") if isinstance(meta, dict) else None)
                 or (brief.archetype if brief else None) or "brand_marketing")
    target = max(5, int(round(end - start)))

    analysed = await analyse_clip_window(
        video.source_file_path, start, end, archetype, brief, target_duration=target)
    if not analysed:
        raise HTTPException(
            status_code=503,
            detail="Clip analysis unavailable (set GOOGLE_CLOUD_PROJECT to enable Gemini video).",
        )

    script = {
        "hook_variants": [],
        "body": "",
        "cta": "",
        "full_script": analysed["full_script"],
        "storyboard": analysed["storyboard"],
    }
    video.render_spec = {
        **(video.render_spec or {}),
        "script": script,
        "script_archetype": archetype,
        "clip_transcript": analysed["transcript"],
    }
    await db.commit()

    return {
        "storyboard": analysed["storyboard"],
        "transcript": analysed["transcript"],
        "full_script": analysed["full_script"],
        "archetype": archetype,
    }


class StoryBeatIn(BaseModel):
    beat: str
    text: str
    visual: str
    duration: int


class StoryboardImagesRequest(BaseModel):
    beats: list[StoryBeatIn]


async def _qc_storyboard_shot(url: str | None, shot_index: int, profiles: dict, scene: str):
    """Run Vision QC on a generated storyboard frame. Returns a QCResult or None
    (stub/missing image / no profiles). Never raises."""
    import os
    from services.vision_qc import validate_shot

    if not url or not profiles or not url.startswith("/uploads/"):
        return None
    local_path = os.path.join(settings.UPLOAD_DIR, url[len("/uploads/"):])
    if not os.path.exists(local_path):
        return None
    try:
        return await validate_shot(
            image_path=local_path, shot_index=shot_index,
            character_profiles=profiles, scene_context=(scene or "")[:100],
        )
    except Exception as e:
        logger.warning("[storyboard] QC failed for shot %d: %s", shot_index, e)
        return None


@router.post("/{video_id}/storyboard-images")
async def generate_storyboard_images(
    video_id: uuid.UUID,
    body: StoryboardImagesRequest,
    db: AsyncSession = Depends(get_db),
):
    """Generate one frame per beat through the full 6-layer composer so Face /
    Location Authority + locale/casting flow into every beat, with per-beat Vision
    QC and a bounded auto-retry on critical character drift."""
    import asyncio
    from services.broll_generator import generate_broll_for_opportunity
    from services.broll_prompt_composer import compose_broll_prompt
    from services.bible_ref_builder import (
        build_character_profiles_for_qc, build_character_ref_map, ref_map_from_names,
    )
    from services.campaign_continuity import update_character_state

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    brief = await fetch_brief(video.project_id, db)
    bible = await fetch_bible(video.project_id, db)
    rs = video.render_spec or {}
    cast_beats = {b["index"]: b for b in (rs.get("storyboard_cast") or [])
                  if isinstance(b, dict) and isinstance(b.get("index"), int)}
    retry_cap = max(0, settings.STORYBOARD_QC_RETRY_CAP)

    async def gen_one(i: int, beat: StoryBeatIn) -> dict:
        seg = {"text": beat.text, "type": beat.beat}
        opp = {"description": beat.visual, "suggested_prompt": beat.visual}

        # Explicit per-beat scope when extract-cast has run; else let the composer scan.
        vis_chars = vis_locs = None
        cb = cast_beats.get(i)
        if cb is not None:
            vis_chars = cb.get("characters") or []
            loc = cb.get("location")
            vis_locs = [loc] if loc else []

        try:
            prompt, ref_paths = await compose_broll_prompt(
                segment=seg, opportunity=opp, bible=bible, brief=brief,
                visible_characters=vis_chars, visible_locations=vis_locs,
            )
        except Exception as e:
            logger.warning("Storyboard compose failed for beat '%s': %s", beat.beat, e)
            return {"url": None, "qc": None, "needs_review": False}

        # Profiles for the characters scoped into this beat (for QC).
        if bible and vis_chars is not None:
            char_ref_map = ref_map_from_names(bible, vis_chars)
        elif bible:
            char_ref_map = build_character_ref_map(bible, prompt)
        else:
            char_ref_map = {}
        profiles = build_character_profiles_for_qc(bible, char_ref_map) if bible else {}

        url = None
        qc = None
        needs_review = False
        cur_prompt = prompt
        for attempt in range(retry_cap + 1):
            try:
                url = await generate_broll_for_opportunity(
                    prompt=cur_prompt, bible_ctx={}, reference_image_paths=ref_paths)
            except Exception as e:
                logger.warning("Storyboard image gen failed for beat '%s': %s", beat.beat, e)
                url = None
                break

            qc = await _qc_storyboard_shot(url, i, profiles, beat.text)
            critical = bool(qc and not qc.passed
                            and any(v.severity == "critical" for v in qc.violations))
            if not critical or attempt >= retry_cap:
                needs_review = critical
                break
            # Drift correction — re-emphasize the locked face before retrying.
            drift = "; ".join(v.message for v in qc.violations if v.severity == "critical")
            cur_prompt = (prompt + "\n\n[CONSISTENCY CORRECTION] Previous attempt drifted: "
                          + drift + ". Strictly match the FACE AUTHORITY description above.")

        if bible and char_ref_map:
            for name in char_ref_map:
                update_character_state(video.project_id, name)

        return {"url": url, "qc": qc.to_dict() if qc else None, "needs_review": needs_review}

    results = list(await asyncio.gather(*[gen_one(i, b) for i, b in enumerate(body.beats)]))
    image_urls = [r["url"] for r in results]
    qc_list = [r["qc"] for r in results]

    video.render_spec = {
        **(video.render_spec or {}),
        "storyboard_images": image_urls,
        "storyboard_qc": qc_list,
    }
    await db.commit()

    return {
        "image_urls": image_urls,
        "qc": qc_list,
        "needs_review": [r["needs_review"] for r in results],
    }


@router.post("/{video_id}/storyboard-clips")
async def generate_storyboard_clips(
    video_id: uuid.UUID,
    body: StoryboardImagesRequest,
    db: AsyncSession = Depends(get_db),
):
    """Animate each storyboard still into a short motion clip (Vertex Veo). No-op
    unless settings.MOTION_VIDEO_MODE == 'veo'. Stores URLs in
    render_spec['storyboard_clips']; the assembler uses them in place of Ken Burns.
    Per-beat failures fall back to the still (null clip)."""
    import asyncio
    from services.video_generator import animate_still

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    if (settings.MOTION_VIDEO_MODE or "off").lower() != "veo":
        return {"status": "off", "clips": []}

    rs = video.render_spec or {}
    images = rs.get("storyboard_images") or []
    # Per-beat cast map (index → {characters, location, speaker}) for the continuity
    # heuristic and the dialogue/voiceover split.
    cast = {b["index"]: b for b in (rs.get("storyboard_cast") or [])
            if isinstance(b, dict) and isinstance(b.get("index"), int)}

    # Hybrid dialogue: only beats with an on-camera speaker get Veo-generated lip-synced
    # audio; narration/b-roll beats animate silently (TTS is layered at assembly).
    brief_res = await db.execute(
        select(CreativeBrief).where(CreativeBrief.project_id == video.project_id))
    brief = brief_res.scalar_one_or_none()
    delivery_mode = (rs.get("delivery_mode")
                     or ((brief.output or {}).get("delivery_mode") if brief else None)
                     or "voiceover")

    def _valid(idx: int) -> str | None:
        u = images[idx] if 0 <= idx < len(images) else None
        return u if (u and not u.startswith("https://placehold.co")) else None

    def _continuous(i: int) -> bool:
        """True if beat i and i+1 are the same scene — same location + a shared
        character — so interpolating still[i] → still[i+1] reads as one moving shot
        rather than a morph between unrelated scenes."""
        a, b = cast.get(i), cast.get(i + 1)
        if not a or not b:
            return False
        if (a.get("location") or "") != (b.get("location") or "") or not a.get("location"):
            return False
        return bool(set(a.get("characters") or []) & set(b.get("characters") or []))

    n = len(body.beats)

    def _speaker(i: int) -> str | None:
        b = cast.get(i)
        return b.get("speaker") if isinstance(b, dict) else None

    # Which beats carry their own (Veo-generated) dialogue audio — the assembler reads
    # this to avoid double-voicing them with TTS.
    has_dialogue: list[bool] = [False] * n

    async def animate_one(i: int, beat: StoryBeatIn) -> str | None:
        img = _valid(i)
        if not img:
            return None
        # End frame = next still only when it's the same continuous scene. Skip last-frame
        # interpolation for spoken beats — a morph fights the lip motion.
        speaker = _speaker(i) if delivery_mode == "dialogue" else None
        last = _valid(i + 1) if (i + 1 < n and _continuous(i) and not speaker) else None
        if speaker and (beat.text or "").strip():
            has_dialogue[i] = True
            motion_prompt = (f'{beat.visual}. {speaker} says: "{beat.text.strip()}". '
                             f"Natural lip-sync to the spoken line, locked framing, no scene change.")
        else:
            motion_prompt = f"{beat.visual}. Subtle natural motion, locked framing, no scene change."
        return await animate_still(
            img, motion_prompt.strip(), duration=float(beat.duration or 6),
            last_frame_path=last, generate_audio=has_dialogue[i],
        )

    clips = list(await asyncio.gather(*[animate_one(i, b) for i, b in enumerate(body.beats)]))
    # A beat whose Veo clip failed (null) has no native audio even if it was a speaker beat.
    has_dialogue = [bool(c) and has_dialogue[i] for i, c in enumerate(clips)]
    video.render_spec = {**rs, "storyboard_clips": clips, "clip_has_dialogue": has_dialogue}
    await db.commit()
    return {"status": "ready", "clips": clips, "has_dialogue": has_dialogue}


# ── Cinematic pipeline (Narrative → Scene → Shot → Video) ─────────────────────
# These endpoints only run for source_mode == "cinematic"; the legacy generate
# flow above is untouched. State lives at render_spec['cinematic'] (scenes → shots).

class PlanScenesRequest(BaseModel):
    archetype: str | None = None


@router.post("/{video_id}/plan-scenes")
async def plan_scenes_endpoint(
    video_id: uuid.UUID, body: PlanScenesRequest, db: AsyncSession = Depends(get_db),
):
    """Phase 2: decompose the storyboard into a scene → shot tree (wide/medium/close
    coverage with camera intent). Requires a script; reuses storyboard_cast for scene
    grouping. Stores render_spec['cinematic'] with timing_status='estimated'."""
    from services.scene_planner import plan_scenes

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    rs = video.render_spec or {}
    storyboard = ((rs.get("script") or {}).get("storyboard")) or []
    if not storyboard:
        raise HTTPException(status_code=400, detail="Generate a script first")

    brief = await fetch_brief(video.project_id, db)
    archetype = (body.archetype or rs.get("script_archetype")
                 or (brief.archetype if brief else None) or "brand_marketing")
    cinematic = await plan_scenes(
        storyboard, rs.get("storyboard_cast") or [], rs.get("narrative"), brief, archetype)

    video.render_spec = {**rs, "cinematic": cinematic}
    await db.commit()
    return cinematic


async def _gen_one_keyframe(shot: dict, bible, brief, retry_cap: int) -> dict:
    """Compose + generate one shot keyframe through the 6-layer composer (Face/Location
    Authority + locale), with Vision-QC drift retry. Mirrors generate_storyboard_images
    but keyed off a cinematic shot's framing + camera intent. Returns {url, qc, needs_review}."""
    from services.broll_generator import generate_broll_for_opportunity
    from services.broll_prompt_composer import compose_broll_prompt
    from services.bible_ref_builder import (
        build_character_profiles_for_qc, build_character_ref_map, ref_map_from_names,
    )

    # Framing comes from the beat type; the camera intent + shot type sharpen the prompt.
    seg = {"text": shot.get("text") or shot.get("visual") or "", "type": shot.get("framing") or "broll"}
    intent = ", ".join(x for x in [shot.get("shot_type"), shot.get("camera_intent")] if x)
    opp_desc = f"{shot.get('visual') or ''}. {intent}".strip(". ")
    opp = {"description": opp_desc, "suggested_prompt": opp_desc}
    vis_chars = shot.get("visible_characters") or []
    loc = shot.get("location")
    vis_locs = [loc] if loc else []

    try:
        prompt, ref_paths = await compose_broll_prompt(
            segment=seg, opportunity=opp, bible=bible, brief=brief,
            visible_characters=vis_chars, visible_locations=vis_locs,
        )
    except Exception as e:
        logger.warning("[cinematic] keyframe compose failed for %s: %s", shot.get("id"), e)
        return {"url": None, "qc": None, "needs_review": False}

    if bible and vis_chars:
        char_ref_map = ref_map_from_names(bible, vis_chars)
    elif bible:
        char_ref_map = build_character_ref_map(bible, prompt)
    else:
        char_ref_map = {}
    profiles = build_character_profiles_for_qc(bible, char_ref_map) if bible else {}

    url = None
    qc = None
    needs_review = False
    cur_prompt = prompt
    for attempt in range(retry_cap + 1):
        try:
            url = await generate_broll_for_opportunity(
                prompt=cur_prompt, bible_ctx={}, reference_image_paths=ref_paths)
        except Exception as e:
            logger.warning("[cinematic] keyframe gen failed for %s: %s", shot.get("id"), e)
            url = None
            break
        qc = await _qc_storyboard_shot(url, shot.get("index", 0), profiles, shot.get("text") or "")
        critical = bool(qc and not qc.passed
                        and any(v.severity == "critical" for v in qc.violations))
        if not critical or attempt >= retry_cap:
            needs_review = critical
            break
        drift = "; ".join(v.message for v in qc.violations if v.severity == "critical")
        cur_prompt = (prompt + "\n\n[CONSISTENCY CORRECTION] Previous attempt drifted: "
                      + drift + ". Strictly match the FACE AUTHORITY description above.")
    return {"url": url, "qc": qc.to_dict() if qc else None, "needs_review": needs_review}


@router.post("/{video_id}/keyframes")
async def generate_keyframes(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Phase 4: generate the start keyframe (keyframe_a) for every cinematic shot. The
    end frame for Veo interpolation is taken from the next shot's keyframe in /shot-clips,
    so one image per shot is enough. Reuses the storyboard image composer + Vision-QC."""
    import asyncio
    from services.scene_planner import flatten_shots

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    rs = video.render_spec or {}
    cinematic = rs.get("cinematic")
    if not cinematic:
        raise HTTPException(status_code=400, detail="Plan scenes first")

    brief = await fetch_brief(video.project_id, db)
    bible = await fetch_bible(video.project_id, db)
    retry_cap = max(0, settings.STORYBOARD_QC_RETRY_CAP)

    shots = flatten_shots(cinematic)
    results = await asyncio.gather(*[_gen_one_keyframe(s, bible, brief, retry_cap) for s in shots])
    for shot, r in zip(shots, results):
        shot["keyframe_a"] = r["url"]
        shot["qc"] = r["qc"]
        shot["needs_review"] = r["needs_review"]

    video.render_spec = {**rs, "cinematic": cinematic}
    await db.commit()
    return {
        "keyframes": [s.get("keyframe_a") for s in shots],
        "needs_review": [s.get("needs_review", False) for s in shots],
    }


@router.post("/{video_id}/shot-clips")
async def generate_shot_clips(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Phase 4: animate each shot's keyframe into a Veo clip (keyframe-A → keyframe-B
    interpolation, lip-synced audio for on-camera dialogue shots). No-op unless
    MOTION_VIDEO_MODE=='veo' — without it the EDL falls back to keyframe stills + Ken
    Burns. Writes shot.clip_url + shot.has_dialogue."""
    import asyncio
    from services.video_generator import animate_still, _snap_bucket  # noqa: F401
    from services.scene_planner import flatten_shots

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    rs = video.render_spec or {}
    cinematic = rs.get("cinematic")
    if not cinematic:
        raise HTTPException(status_code=400, detail="Plan scenes first")

    if (settings.MOTION_VIDEO_MODE or "off").lower() != "veo":
        return {"status": "off", "clips": []}

    brief = await fetch_brief(video.project_id, db)
    delivery_mode = (rs.get("delivery_mode")
                     or ((brief.output or {}).get("delivery_mode") if brief else None)
                     or "voiceover")

    shots = flatten_shots(cinematic)

    def _same_scene_next(i: int) -> bool:
        return i + 1 < len(shots) and shots[i].get("scene_id") == shots[i + 1].get("scene_id")

    async def animate_one(i: int, shot: dict) -> str | None:
        img = shot.get("keyframe_a")
        if not img or str(img).startswith("https://placehold.co"):
            return None
        speaker = shot.get("speaker") if delivery_mode == "dialogue" else None
        text = (shot.get("text") or "").strip()
        # End frame = next shot's keyframe when it's the same scene (and not a spoken
        # shot — a morph fights lip motion). Mirrors storyboard-clips.
        last = (shots[i + 1].get("keyframe_a")
                if (_same_scene_next(i) and not speaker) else None)
        if last and str(last).startswith("https://placehold.co"):
            last = None
        intent = ", ".join(x for x in [shot.get("camera_intent"), shot.get("shot_type")] if x)
        if speaker and text:
            shot["has_dialogue"] = True
            motion_prompt = (f'{shot.get("visual", "")}. {intent}. {speaker} says: "{text}". '
                             "Natural lip-sync to the spoken line, locked framing, no scene change.")
        else:
            shot["has_dialogue"] = False
            motion_prompt = f'{shot.get("visual", "")}. {intent}. Subtle natural motion, locked framing.'
        dur = float(shot.get("locked_duration") or shot.get("est_duration") or 6)
        return await animate_still(
            img, motion_prompt.strip(". ").strip(), duration=dur,
            last_frame_path=last, generate_audio=shot.get("has_dialogue", False),
        )

    clips = await asyncio.gather(*[animate_one(i, s) for i, s in enumerate(shots)])
    for shot, clip in zip(shots, clips):
        shot["clip_url"] = clip
        shot["has_dialogue"] = bool(clip) and shot.get("has_dialogue", False)

    video.render_spec = {**rs, "cinematic": cinematic}
    await db.commit()
    return {"status": "ready", "clips": list(clips)}


class LockTimingRequest(BaseModel):
    voice_id: str = "Rachel"


@router.post("/{video_id}/lock-timing")
async def lock_timing(
    video_id: uuid.UUID, body: LockTimingRequest, db: AsyncSession = Depends(get_db),
):
    """Phase 3 (hybrid timing): generate narration audio with word-level timings, probe
    real durations, and LOCK each shot's duration + cut points. Builds cinematic.shot_plan
    (cumulative timeline) — the single flat structure the EDL builder consumes. Dialogue
    shots reuse their Veo clip's native audio; narration shots get per-shot TTS."""
    from services.scene_planner import flatten_shots
    from services.clip_analysis import probe_duration
    from api.voice import _resolve_voice_id, synthesize_with_timestamps, even_word_timings

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    rs = video.render_spec or {}
    cinematic = rs.get("cinematic")
    if not cinematic:
        raise HTTPException(status_code=400, detail="Plan scenes first")

    shots = flatten_shots(cinematic)
    api_key = settings.ELEVENLABS_API_KEY
    resolved_voice_id = await _resolve_voice_id(api_key, body.voice_id) if api_key else None

    def _disk(url: str | None) -> str | None:
        if not url:
            return None
        import os as _os
        p = _os.path.join(settings.UPLOAD_DIR, url.replace("/uploads/", "").lstrip("/"))
        return p if _os.path.exists(p) else None

    audio_generated = False
    for shot in shots:
        text = (shot.get("text") or "").strip()
        est = float(shot.get("est_duration") or 2.0)

        if shot.get("has_dialogue") and shot.get("clip_url"):
            # Veo carries the audio — lock to the clip's real length; distribute words.
            clen = probe_duration(_disk(shot.get("clip_url"))) if shot.get("clip_url") else None
            locked = float(clen) if clen else est
            shot["voice_url"] = None
            shot["word_timings"] = even_word_timings(text, locked)
            audio_generated = True
        elif text and api_key and resolved_voice_id:
            # Narration shot — synthesize with real word timings, lock to its length.
            try:
                url, words, dur = await synthesize_with_timestamps(
                    api_key, resolved_voice_id, text)
                shot["voice_url"] = url
                shot["word_timings"] = words or even_word_timings(text, est)
                shot["locked_duration"] = round(float(dur), 3) if dur else est
                audio_generated = True
                continue
            except Exception as e:
                logger.warning("[cinematic] TTS failed for %s: %s", shot.get("id"), e)
                shot["voice_url"] = None
                shot["word_timings"] = even_word_timings(text, est)
        else:
            # Silent coverage shot (or no API key) — keep the estimate, distribute words.
            shot["voice_url"] = shot.get("voice_url")
            shot["word_timings"] = even_word_timings(text, est) if text else []

        shot["locked_duration"] = round(est, 3)

    # Build the flat, cumulative shot plan the EDL consumes.
    cursor = 0.0
    shot_plan: list[dict] = []
    for shot in shots:
        length = float(shot.get("locked_duration") or shot.get("est_duration") or 2.0)
        shot_plan.append({
            "shot_id": shot.get("id"),
            "scene_id": shot.get("scene_id"),
            "timeline_start": round(cursor, 3),
            "timeline_end": round(cursor + length, 3),
            "clip_url": shot.get("clip_url"),
            "keyframe_a": shot.get("keyframe_a"),
            "voice_url": shot.get("voice_url"),
            "has_dialogue": shot.get("has_dialogue", False),
            "transition_in": shot.get("transition_in", "cut"),
            "word_timings": shot.get("word_timings") or [],
        })
        cursor += length

    cinematic["shot_plan"] = shot_plan
    cinematic["timing_status"] = "locked" if audio_generated else "estimated"
    video.render_spec = {**rs, "cinematic": cinematic}
    await db.commit()
    return {"timing_status": cinematic["timing_status"], "duration": round(cursor, 3),
            "shot_plan": shot_plan}


# ── Character & Prop Bible — cast extraction + canonical references ────────────

def _cast_response(bible) -> dict:
    """Serialize the bible's cast/locations/props for the review surface."""
    def _ref(photos, primary_first=True):
        if not photos:
            return None
        if primary_first:
            return next((p.storage_path for p in photos if p.is_primary), photos[0].storage_path)
        return photos[0].storage_path

    return {
        "characters": [
            {"id": str(c.id), "name": c.name, "description": c.description,
             "profile": c.profile, "voice": c.voice, "source": c.source,
             "reference_url": _ref(c.photos)}
            for c in bible.characters
        ],
        "locations": [
            {"id": str(l.id), "name": l.name, "description": l.description,
             "source": l.source, "reference_url": _ref(l.photos, primary_first=False)}
            for l in bible.locations
        ],
        "props": [
            {"id": str(p.id), "name": p.name, "description": p.description,
             "source": p.source, "reference_url": p.storage_path}
            for p in bible.props
        ],
    }


def _upsert_entities(db: AsyncSession, bible, entities: dict) -> dict:
    """Add new auto entities; skip any whose name already exists (case-insensitive)
    so manually-added or user-edited entities are never clobbered by re-extraction."""
    seen_c = {c.name.strip().lower() for c in bible.characters}
    seen_l = {l.name.strip().lower() for l in bible.locations}
    seen_p = {p.name.strip().lower() for p in bible.props}
    added = {"characters": 0, "locations": 0, "props": 0}

    for c in entities.get("characters", []):
        name = (c.get("name") or "").strip()
        if not name or name.lower() in seen_c:
            continue
        db.add(BibleCharacter(bible_id=bible.id, name=name,
                              description=(c.get("description") or None), source="auto"))
        seen_c.add(name.lower())
        added["characters"] += 1
    for l in entities.get("locations", []):
        name = (l.get("name") or "").strip()
        if not name or name.lower() in seen_l:
            continue
        db.add(BibleLocation(bible_id=bible.id, name=name,
                             description=(l.get("description") or None), source="auto"))
        seen_l.add(name.lower())
        added["locations"] += 1
    for p in entities.get("props", []):
        name = (p.get("name") or "").strip()
        if not name or name.lower() in seen_p:
            continue
        db.add(BibleProp(bible_id=bible.id, name=name,
                         description=(p.get("description") or None), source="auto"))
        seen_p.add(name.lower())
        added["props"] += 1
    return added


@router.post("/{video_id}/extract-cast")
async def extract_cast(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Extract the cast / props / locations the storyboard needs and populate the
    bible. Idempotent — re-running only adds genuinely new entities. Also stores a
    per-beat visibility map so the storyboard image step can scope each beat."""
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    rs = video.render_spec or {}
    storyboard = ((rs.get("script") or {}).get("storyboard")) or []
    if not storyboard:
        raise HTTPException(status_code=400, detail="Generate a script first")

    brief = await fetch_brief(video.project_id, db)
    archetype = rs.get("script_archetype") or (brief.archetype if brief else None) or "brand_marketing"
    entities = await extract_entities(storyboard, brief, archetype)

    bible = await fetch_bible(video.project_id, db)
    if not bible:
        raise HTTPException(status_code=404, detail="Project bible not found")

    added = _upsert_entities(db, bible, entities)
    new_rs = dict(video.render_spec or {})
    new_rs["storyboard_cast"] = entities.get("beats") or []
    video.render_spec = new_rs
    await db.commit()

    bible = await fetch_bible(video.project_id, db)
    return {"added": added, **_cast_response(bible)}


@router.post("/{video_id}/cast/generate-references")
async def generate_cast_references(
    video_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Generate one canonical reference image (+ distilled profile for characters)
    for every bible entity that lacks one. Runs in the background; emits a
    'cast_ref_ready' WS event per entity as it completes."""
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    bible = await fetch_bible(video.project_id, db)
    if not bible:
        raise HTTPException(status_code=404, detail="Project bible not found")

    pending = (
        sum(1 for c in bible.characters if not c.photos)
        + sum(1 for l in bible.locations if not l.photos)
        + sum(1 for p in bible.props if not p.storage_path)
    )
    background_tasks.add_task(_generate_references_task, video.project_id, str(video_id))
    return {"status": "generating", "pending": pending}


async def _make_entity_reference(db: AsyncSession, kind: str, entity, bible, brief) -> str:
    """Generate + store one canonical reference for a bible entity (and, for
    characters, distill the locked profile from it). Returns the reference URL.
    Does NOT commit and does NOT clear existing photos — the caller owns that."""
    from models.project import BibleCharacterPhoto, BibleLocationPhoto
    from services.broll_generator import generate_broll_for_opportunity
    from services.character_profile import generate_character_profile, generate_voice_profile
    from services.canonical_ref import (
        canonical_character_prompt, canonical_location_prompt, canonical_prop_prompt,
    )

    if kind == "character":
        url = await generate_broll_for_opportunity(
            prompt=canonical_character_prompt(entity, bible, brief), bible_ctx={})
        db.add(BibleCharacterPhoto(character_id=entity.id, storage_path=url, is_primary=True))
        await db.flush()
        try:
            entity.profile = await generate_character_profile(url)
        except Exception as e:
            logger.warning("[cast_ref] profile failed for %s: %s", entity.name, e)
        # Voice identity (groundwork for on-camera dialogue clips). Text-only.
        try:
            aud = (getattr(brief, "audience", None) or {}) if brief else {}
            locale = aud.get("region") or aud.get("locale") or ""
            entity.voice = await generate_voice_profile(entity.name, entity.description or "", locale)
        except Exception as e:
            logger.warning("[cast_ref] voice profile failed for %s: %s", entity.name, e)
    elif kind == "location":
        url = await generate_broll_for_opportunity(
            prompt=canonical_location_prompt(entity, bible, brief), bible_ctx={})
        db.add(BibleLocationPhoto(location_id=entity.id, storage_path=url))
    else:  # prop
        url = await generate_broll_for_opportunity(
            prompt=canonical_prop_prompt(entity, bible), bible_ctx={})
        entity.storage_path = url
    return url


async def _generate_references_task(project_id: uuid.UUID, video_id: str) -> None:
    """Background: generate canonical references for entities missing one. Each
    entity is committed independently so a single failure doesn't lose the rest."""
    from db.database import AsyncSessionLocal
    from api.ws import broadcast

    async def _notify(kind: str, entity_id, name: str, url: str | None) -> None:
        try:
            await broadcast(video_id, {
                "type": "cast_ref_ready", "kind": kind,
                "id": str(entity_id), "name": name, "reference_url": url,
            })
        except Exception:
            pass

    async with AsyncSessionLocal() as db:
        bible = await fetch_bible(project_id, db)
        brief = await fetch_brief(project_id, db)
        if not bible:
            return

        pending = (
            [("character", c) for c in bible.characters if not c.photos]
            + [("location", l) for l in bible.locations if not l.photos]
            + [("prop", p) for p in bible.props if not p.storage_path]
        )
        for kind, entity in pending:
            try:
                url = await _make_entity_reference(db, kind, entity, bible, brief)
                await db.commit()
                await _notify(kind, entity.id, entity.name, url)
            except Exception as e:
                logger.warning("[cast_ref] %s ref failed for %s: %s", kind, entity.name, e)
                await db.rollback()


# Video-scoped cast review endpoints (the studio only holds a videoId, so these
# resolve the project internally rather than taking a project_id).
_CAST_KINDS = {"character", "location", "prop"}


def _find_entity(bible, kind: str, entity_id: uuid.UUID):
    if kind == "character":
        return next((c for c in bible.characters if c.id == entity_id), None)
    if kind == "location":
        return next((l for l in bible.locations if l.id == entity_id), None)
    return next((p for p in bible.props if p.id == entity_id), None)


async def _load_video_bible(video_id: uuid.UUID, db: AsyncSession):
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    bible = await fetch_bible(video.project_id, db)
    if not bible:
        raise HTTPException(status_code=404, detail="Project bible not found")
    return video, bible


@router.get("/{video_id}/cast")
async def get_cast(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Return the current cast/locations/props for the review surface."""
    _, bible = await _load_video_bible(video_id, db)
    return _cast_response(bible)


class CastEntityPatch(BaseModel):
    name: str | None = None
    description: str | None = None


@router.patch("/{video_id}/cast/{kind}/{entity_id}")
async def patch_cast_entity(
    video_id: uuid.UUID, kind: str, entity_id: uuid.UUID,
    body: CastEntityPatch, db: AsyncSession = Depends(get_db),
):
    """Edit an entity's name/description. Marks it 'manual' so re-extraction
    won't clobber it."""
    if kind not in _CAST_KINDS:
        raise HTTPException(status_code=400, detail="Invalid entity kind")
    _, bible = await _load_video_bible(video_id, db)
    entity = _find_entity(bible, kind, entity_id)
    if not entity:
        raise HTTPException(status_code=404, detail=f"{kind} not found")
    if body.name is not None and body.name.strip():
        entity.name = body.name.strip()
    if body.description is not None:
        entity.description = body.description or None
    entity.source = "manual"
    await db.commit()
    return {"ok": True}


@router.post("/{video_id}/cast/{kind}/{entity_id}/regenerate")
async def regenerate_cast_reference(
    video_id: uuid.UUID, kind: str, entity_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Regenerate a single entity's canonical reference (replacing any existing
    one). Runs inline so the UI gets the new URL back immediately."""
    if kind not in _CAST_KINDS:
        raise HTTPException(status_code=400, detail="Invalid entity kind")
    video, bible = await _load_video_bible(video_id, db)
    entity = _find_entity(bible, kind, entity_id)
    if not entity:
        raise HTTPException(status_code=404, detail=f"{kind} not found")

    brief = await fetch_brief(video.project_id, db)
    # Drop existing photos so the new reference becomes canonical.
    if kind in ("character", "location"):
        for photo in list(entity.photos):
            await db.delete(photo)
        await db.flush()
    url = await _make_entity_reference(db, kind, entity, bible, brief)
    await db.commit()
    return {"reference_url": url, "profile": getattr(entity, "profile", None)}


class ScriptDraftBeat(BaseModel):
    beat: str = ""
    text: str = ""
    visual: str = ""
    duration: int = 5


class ScriptDraft(BaseModel):
    """The full resumable working state of the Pipeline A script flow — inputs,
    edited script, edited/reordered storyboard beats, the aligned generated images,
    and which step the user is on. Persisted into render_spec so the studio can be
    left and resumed exactly where it was."""

    idea: str = ""
    audience: str = ""
    tone: str = "engaging"
    duration: int = 60
    step: int = 1
    full_script: str = ""
    storyboard: list[ScriptDraftBeat] = []
    storyboard_images: list[str | None] = []
    # Cinematic mode only — the narrative spec from /narrative, carried so the
    # studio can resume on the Narrative step. None for the legacy generate flow.
    narrative: dict | None = None


@router.get("/{video_id}/draft")
async def get_script_draft(video_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Return the saved working state so ScriptGenerator can resume on mount.
    Reads straight from the DB (not a stale prop) so it survives tab switches
    and full navigation away from the project."""
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    rs = video.render_spec or {}
    # source_mode tells the studio whether to run the cinematic Narrative step.
    brief = await fetch_brief(video.project_id, db)
    return {
        "draft": rs.get("script_draft"),
        "script": rs.get("script"),
        "storyboard_images": rs.get("storyboard_images") or [],
        "delivery_mode": rs.get("delivery_mode") or "voiceover",
        "narrative": rs.get("narrative"),
        "source_mode": (brief.source_mode if brief else None),
    }


@router.post("/{video_id}/draft")
async def save_script_draft(
    video_id: uuid.UUID,
    body: ScriptDraft,
    db: AsyncSession = Depends(get_db),
):
    """Autosave the working state. Also keeps the render-facing fields
    (script.storyboard / storyboard_images) aligned with the latest edits so a
    render after resuming uses the reordered/edited beats — assembly_a reads
    those. Early-step saves (no storyboard yet) don't clobber a generated script."""
    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    rs = dict(video.render_spec or {})
    rs["script_draft"] = body.model_dump()

    # Keep the canonical narrative copy aligned with edits made in the studio.
    if body.narrative:
        rs["narrative"] = body.narrative

    if body.storyboard:
        # Reached the storyboard — mirror the edits into the render-facing copy.
        script = dict(rs.get("script") or {})
        script["storyboard"] = [b.model_dump() for b in body.storyboard]
        if body.full_script:
            script["full_script"] = body.full_script
        rs["script"] = script
        rs["storyboard_images"] = body.storyboard_images

    video.render_spec = rs
    await db.commit()
    return {"saved": True}


_HOOK_POLICY = {
    "none": "Do NOT open with a creator hook. Cold-open directly on the problem or the product.",
    "soft": "Open with a soft, inviting hook.",
    "standard": "Open with a clear, curiosity-driven hook.",
    "strong": "Open with a strong pattern-interrupt hook.",
    "discovered": "Lead with the single strongest line in the content.",
}
_CTA_POLICY = {
    "hard": "End with a hard, direct call to action.",
    "soft": "End with a soft, low-pressure call to action.",
    "none": "Do not include a call to action.",
    "follow": "End by inviting the viewer to follow.",
}


def _brief_context(brief, req: ScriptRequest) -> dict:
    """Assemble the script context from the brief, with request fields overriding."""
    ctx = {
        "audience": req.target_audience or "", "language": "", "region": "", "locale": "",
        "core_message": "", "cta": "", "must_say": [], "mandatory_claims": [],
        "banned_words": [], "emotional_register": req.tone or "",
        "delivery_mode": req.delivery_mode or "voiceover",
    }
    if brief:
        aud, msg, tone = brief.audience or {}, brief.message or {}, brief.tone or {}
        ctx["delivery_mode"] = req.delivery_mode or (brief.output or {}).get("delivery_mode") or "voiceover"
        ctx["audience"] = req.target_audience or aud.get("audience") or ""
        ctx["language"] = aud.get("language") or ""
        ctx["region"] = aud.get("region") or ""
        ctx["locale"] = aud.get("locale") or ""
        ctx["core_message"] = msg.get("core_message") or ""
        ctx["cta"] = msg.get("cta") or ""
        ctx["must_say"] = msg.get("must_say") or []
        ctx["mandatory_claims"] = msg.get("mandatory_claims") or []
        ctx["banned_words"] = msg.get("banned_words") or []
        ctx["emotional_register"] = tone.get("emotional_register") or req.tone or ""
    return ctx


def _build_script_prompt(req: ScriptRequest, archetype: str, ctx: dict) -> str:
    a = archetypes.get_archetype(archetype)
    beats = " → ".join(a["structure"])
    allowed = ", ".join(a["structure"])
    lo, hi = archetypes.beat_bounds(archetype)
    lang = (f'Write in {ctx["language"]}, preserving its natural idiom (code-mixed stays '
            f'code-mixed, e.g. Tanglish reads as Tanglish, not translated English). '
            if ctx["language"] else "")
    core = f'Core message to land: {ctx["core_message"]}. ' if ctx["core_message"] else ""
    must = f'Include these must-say lines verbatim: {ctx["must_say"]}. ' if ctx["must_say"] else ""
    claims = f'Include these mandatory claims/disclaimers: {ctx["mandatory_claims"]}. ' if ctx["mandatory_claims"] else ""
    banned = f'Never use these words / off-limits topics: {ctx["banned_words"]}. ' if ctx["banned_words"] else ""

    # Delivery mode steers how each beat's `text` reads — narrated voiceover (off-camera)
    # vs the actual line a character speaks on camera (drives lip-synced animation later).
    if (ctx.get("delivery_mode") or "voiceover") == "dialogue":
        delivery = ('This video is performed as ON-CAMERA DIALOGUE. Write each beat\'s "text" as '
                    'the actual spoken line a character says on camera — first person, in quotes, '
                    'natural conversational delivery (not narration). Name the speaking character in '
                    'the "visual" direction so it stays consistent across beats. ')
    else:
        delivery = ('This video is narrated as VOICEOVER (off-camera). Write each beat\'s "text" as '
                    'spoken narration to read aloud over the visuals. ')

    return f"""You are writing a short-form video script for a "{a['label']}" piece.
Use these stages as the backbone, in order: {beats}.
Produce between {lo} and {hi} storyboard beats total — you MAY split a stage into
consecutive beats when it needs more room, or drop a stage that genuinely doesn't apply
to this idea. Don't pad: a simple idea should use fewer beats, a rich one more.
{_HOOK_POLICY.get(a['hook'], 'Open with a hook.')} {_CTA_POLICY.get(a['cta'], 'End with a CTA.')}

{delivery}Idea: {req.idea}
Audience: {ctx['audience'] or 'general'}. {lang}
Emotional register: {ctx['emotional_register'] or 'natural'}. Pacing: {a['default_pacing']}.
{core}{must}{claims}{banned}Target duration: {req.duration_seconds} seconds.
No single beat may exceed 8 seconds; if content needs more time, split it into an
additional beat.

Return ONLY valid JSON:
{{
  "hook_variants": ["single best opening line (or the cold-open first line if this archetype uses no hook)"],
  "body": "main script body text",
  "cta": "call to action text ({a['cta']} style)",
  "full_script": "complete script ready to read aloud",
  "storyboard": [
    {{"beat": "<one of: {allowed}>", "text": "spoken text for this beat", "visual": "specific visual direction", "duration": "integer seconds, max 8"}}
  ]
}}"""


def _archetype_stub(archetype: str, ctx: dict, req: ScriptRequest) -> ScriptOut:
    """Structure-shaped fallback when no AI provider is configured/available."""
    a = archetypes.get_archetype(archetype)
    struct = a["structure"] or ["hook", "body", "cta"]
    per = min(8, max(2, int(req.duration_seconds / max(1, len(struct)))))  # 8s cap for Veo
    subject = ctx["core_message"] or req.idea
    storyboard = [
        {"beat": beat, "text": f"[{beat}] {subject}"[:140],
         "visual": f"{a['broll_strategy']} shot for the {beat} beat", "duration": per}
        for beat in struct
    ]
    hook = "" if a["hook"] == "none" else f"{req.idea} — here's why it matters."
    hook_variants = [hook] if hook else [subject]
    cta = ctx["cta"] or ("" if a["cta"] == "none" else "Follow for more.")
    body = " ".join(s["text"] for s in storyboard)
    full = (f"[hook] {hook}\n" if hook else "") + body + (f"\n[cta] {cta}" if cta else "")
    return ScriptOut(hook_variants=hook_variants, body=body, cta=cta, full_script=full, storyboard=storyboard)


async def _generate_with_gemini(req: ScriptRequest, archetype: str, ctx: dict) -> ScriptOut:
    import asyncio
    from google import genai
    from google.genai import types

    client = genai.Client()
    response = await asyncio.to_thread(
        client.models.generate_content,
        model="gemini-2.5-flash",
        contents=_build_script_prompt(req, archetype, ctx),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    data = json.loads(response.text)
    return ScriptOut(**data)


async def _generate_with_gpt(req: ScriptRequest, api_key: str, archetype: str, ctx: dict) -> ScriptOut:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=api_key)

    response = await client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": _build_script_prompt(req, archetype, ctx)}],
        response_format={"type": "json_object"},
        max_tokens=1500,
    )
    data = json.loads(response.choices[0].message.content)
    return ScriptOut(**data)
