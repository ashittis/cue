import uuid
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from db.database import get_db
from models.project import ProjectVideo
from utils.config import settings

router = APIRouter(prefix="/script", tags=["script"])


class ScriptRequest(BaseModel):
    idea: str
    target_audience: str = ""
    tone: str = "engaging"
    duration_seconds: int = 60
    hook_variants: int = 1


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

    gcp_project = settings.GOOGLE_CLOUD_PROJECT
    openai_key = settings.OPENAI_API_KEY

    script = None
    errors: list[str] = []

    if gcp_project:
        try:
            script = await _generate_with_gemini(body)
        except Exception as e:
            logger.warning("Gemini failed, falling back to GPT: %s", e)
            errors.append(f"Gemini: {e}")

    if script is None and openai_key:
        try:
            script = await _generate_with_gpt(body, openai_key)
        except Exception as e:
            logger.error("GPT failed: %s", e, exc_info=True)
            errors.append(f"GPT: {e}")

    if script is None:
        raise HTTPException(
            status_code=502,
            detail=f"All AI providers failed: {'; '.join(errors) or 'no providers configured'}",
        )

    # Store render_spec with script data
    video.render_spec = {
        **(video.render_spec or {}),
        "script": script.model_dump(),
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

    result = await db.execute(select(ProjectVideo).where(ProjectVideo.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    async def gen_one(beat: StoryBeatIn) -> str | None:
        try:
            prompt = (
                f"Vertical 9:16 cinematic video frame for a short-form social video. "
                f"Shot: {beat.visual}. "
                f'On-screen moment: "{beat.text}". '
                f"High quality, photorealistic, dramatic lighting."
            )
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


def _build_script_prompt(req: ScriptRequest) -> str:
    return f"""You are a short-form video script writer specialising in high-retention social content.

First, analyse the concept and audience to decide: what narrative angle, emotional hook, and story structure will perform best? Consider platform psychology, scroll-stopping opening patterns, and what genuinely resonates with this audience.

Then, using that analysis, write one polished script.

Idea: {req.idea}
Target audience: {req.target_audience or "general"}
Tone: {req.tone}
Duration: {req.duration_seconds} seconds

Return ONLY valid JSON:
{{
  "hook_variants": ["single best opening line — the hook that will stop the scroll"],
  "body": "main script body text",
  "cta": "call to action text",
  "full_script": "complete script starting with the hook, then body, then CTA — ready to read aloud",
  "storyboard": [
    {{"beat": "hook|problem|solution|proof|cta", "text": "spoken text for this beat", "visual": "specific visual direction", "duration": 5}}
  ]
}}"""


async def _generate_with_gemini(req: ScriptRequest) -> ScriptOut:
    import asyncio
    from google import genai
    from google.genai import types

    client = genai.Client()
    response = await asyncio.to_thread(
        client.models.generate_content,
        model="gemini-2.5-flash",
        contents=_build_script_prompt(req),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    data = json.loads(response.text)
    return ScriptOut(**data)


async def _generate_with_gpt(req: ScriptRequest, api_key: str) -> ScriptOut:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=api_key)

    response = await client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": _build_script_prompt(req)}],
        response_format={"type": "json_object"},
        max_tokens=1500,
    )
    data = json.loads(response.choices[0].message.content)
    return ScriptOut(**data)
