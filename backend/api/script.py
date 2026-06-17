import uuid
import os
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

from db.database import get_db
from models.project import ProjectVideo

router = APIRouter(prefix="/script", tags=["script"])


class ScriptRequest(BaseModel):
    idea: str
    target_audience: str = ""
    tone: str = "engaging"
    duration_seconds: int = 60
    hook_variants: int = 3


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

    gcp_project = os.getenv("GOOGLE_CLOUD_PROJECT", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    try:
        if gcp_project:
            script = await _generate_with_gemini(body)
        elif openai_key:
            script = await _generate_with_gpt(body, openai_key)
        else:
            script = STUB_SCRIPT
    except Exception as e:
        logger.error("Script generation failed: %s", e, exc_info=True)
        raise HTTPException(status_code=502, detail=f"Script generation failed: {e}")

    # Store render_spec with script data
    video.render_spec = {
        **(video.render_spec or {}),
        "script": script.model_dump(),
    }
    await db.commit()

    return script


def _build_script_prompt(req: ScriptRequest) -> str:
    return f"""You are a short-form video script writer. Create a compelling script for this idea.

Idea: {req.idea}
Target audience: {req.target_audience or "general"}
Tone: {req.tone}
Duration: {req.duration_seconds} seconds
Hook variants needed: {req.hook_variants}

Return ONLY valid JSON matching this schema:
{{
  "hook_variants": ["hook 1", "hook 2", "hook 3"],
  "body": "main script body text",
  "cta": "call to action text",
  "full_script": "complete formatted script",
  "storyboard": [
    {{"beat": "hook|problem|solution|proof|cta", "text": "spoken text", "visual": "visual description", "duration": 5}}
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
