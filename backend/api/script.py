import uuid
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from db.database import get_db
from models.project import ProjectVideo, CreativeBrief
from services import archetypes
from utils.config import settings

router = APIRouter(prefix="/script", tags=["script"])


class ScriptRequest(BaseModel):
    idea: str
    target_audience: str = ""
    tone: str = "engaging"
    duration_seconds: int = 60
    hook_variants: int = 1
    archetype: str | None = None  # per-call override; else the project brief's archetype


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
    }
    await db.commit()

    return script


class StoryBeatIn(BaseModel):
    beat: str
    text: str
    visual: str
    duration: int


class StoryboardImagesRequest(BaseModel):
    beats: list[StoryBeatIn]


@router.post("/{video_id}/storyboard-images")
async def generate_storyboard_images(
    video_id: uuid.UUID,
    body: StoryboardImagesRequest,
    db: AsyncSession = Depends(get_db),
):
    import asyncio
    from services.broll_generator import generate_broll_for_opportunity
    from services.broll_prompt_composer import _locale_casting_block
    from services.style_presets import get_preset
    from models.project import ProjectBible

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Load brief + bible so generated frames reflect locale/casting and the style bible
    brief = (await db.execute(select(CreativeBrief).where(CreativeBrief.project_id == video.project_id))).scalar_one_or_none()
    bible = (await db.execute(select(ProjectBible).where(ProjectBible.project_id == video.project_id))).scalar_one_or_none()
    locale_block = _locale_casting_block(brief) or ""
    style_block = get_preset(bible.style_preset if bible else "cinematic")

    async def gen_one(beat: StoryBeatIn) -> str | None:
        try:
            prompt = "\n".join(p for p in [
                locale_block,
                f'Vertical 9:16 cinematic video frame for a short-form social video. '
                f'Shot: {beat.visual}. On-screen moment: "{beat.text}".',
                style_block,
            ] if p)
            return await generate_broll_for_opportunity(prompt=prompt, bible_ctx={})
        except Exception as e:
            logger.warning("Storyboard image gen failed for beat '%s': %s", beat.beat, e)
            return None

    image_urls = list(await asyncio.gather(*[gen_one(b) for b in body.beats]))

    video.render_spec = {
        **(video.render_spec or {}),
        "storyboard_images": image_urls,
    }
    await db.commit()

    return {"image_urls": image_urls}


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
    return {
        "draft": rs.get("script_draft"),
        "script": rs.get("script"),
        "storyboard_images": rs.get("storyboard_images") or [],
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
    }
    if brief:
        aud, msg, tone = brief.audience or {}, brief.message or {}, brief.tone or {}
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
    lang = (f'Write in {ctx["language"]}, preserving its natural idiom (code-mixed stays '
            f'code-mixed, e.g. Tanglish reads as Tanglish, not translated English). '
            if ctx["language"] else "")
    core = f'Core message to land: {ctx["core_message"]}. ' if ctx["core_message"] else ""
    must = f'Include these must-say lines verbatim: {ctx["must_say"]}. ' if ctx["must_say"] else ""
    claims = f'Include these mandatory claims/disclaimers: {ctx["mandatory_claims"]}. ' if ctx["mandatory_claims"] else ""
    banned = f'Never use these words / off-limits topics: {ctx["banned_words"]}. ' if ctx["banned_words"] else ""
    return f"""You are writing a short-form video script for a "{a['label']}" piece.
Follow THIS structure exactly — one storyboard beat per stage: {beats}.
{_HOOK_POLICY.get(a['hook'], 'Open with a hook.')} {_CTA_POLICY.get(a['cta'], 'End with a CTA.')}

Idea: {req.idea}
Audience: {ctx['audience'] or 'general'}. {lang}
Emotional register: {ctx['emotional_register'] or 'natural'}. Pacing: {a['default_pacing']}.
{core}{must}{claims}{banned}Target duration: {req.duration_seconds} seconds.

Return ONLY valid JSON:
{{
  "hook_variants": ["single best opening line (or the cold-open first line if this archetype uses no hook)"],
  "body": "main script body text",
  "cta": "call to action text ({a['cta']} style)",
  "full_script": "complete script ready to read aloud",
  "storyboard": [
    {{"beat": "<one of: {allowed}>", "text": "spoken text for this beat", "visual": "specific visual direction", "duration": 5}}
  ]
}}"""


def _archetype_stub(archetype: str, ctx: dict, req: ScriptRequest) -> ScriptOut:
    """Structure-shaped fallback when no AI provider is configured/available."""
    a = archetypes.get_archetype(archetype)
    struct = a["structure"] or ["hook", "body", "cta"]
    per = max(2, int(req.duration_seconds / max(1, len(struct))))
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
