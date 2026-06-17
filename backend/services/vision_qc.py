"""
Vision QC — Post-generation validation.
Uses Gemini Vision (Vertex AI) as primary, GPT-4o Vision as fallback.
Non-blocking: logs warnings only, no auto-retry in v1.
"""

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class QCViolation:
    type: str       # "age_drift" | "forbidden_attire" | "environment_mismatch"
    severity: str   # "warning" | "critical"
    character: str
    expected: str
    observed: str
    message: str

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "severity": self.severity,
            "character": self.character,
            "expected": self.expected,
            "observed": self.observed,
            "message": self.message,
        }


@dataclass
class QCResult:
    shot_index: int
    violations: List[QCViolation] = field(default_factory=list)
    passed: bool = True

    def to_dict(self) -> dict:
        return {
            "shot_index": self.shot_index,
            "violations": [v.to_dict() for v in self.violations],
            "passed": self.passed,
        }


def _build_qc_prompt(character_profiles: Dict[str, dict], scene_context: str) -> str:
    expected_lines = []
    for name, profile in character_profiles.items():
        parts = [f"{name}:"]
        if profile.get("apparent_age"):
            parts.append(f"expected age {profile['apparent_age']}")
        if profile.get("forbidden_attire"):
            forbidden = profile["forbidden_attire"]
            if isinstance(forbidden, list):
                forbidden = ", ".join(forbidden)
            parts.append(f"forbidden attire: {forbidden}")
        expected_lines.append(" ".join(parts))

    expected_block = "\n".join(expected_lines)
    return (
        "You are a QC inspector for short-form video b-roll. Analyze this image for "
        "consistency violations against the expected character state.\n\n"
        f"Scene context: {scene_context}\n\n"
        f"EXPECTED CHARACTER STATE:\n{expected_block}\n\n"
        "Check for:\n"
        "1. AGE DRIFT: Character appears >5 years older/younger than expected age.\n"
        "2. FORBIDDEN ATTIRE: Character wears something on their forbidden list.\n"
        "3. ENVIRONMENT MISMATCH: Scene doesn't match described context.\n\n"
        "Return ONLY valid JSON, no other text:\n"
        '{"violations": [{"type": "age_drift|forbidden_attire|environment_mismatch", '
        '"severity": "warning|critical", "character": "name or N/A", '
        '"expected": "what was expected", "observed": "what is in the image", '
        '"message": "brief description"}]}\n'
        'If no violations: {"violations": []}'
    )


def _parse_violations(data: dict, shot_index: int) -> QCResult:
    violations: List[QCViolation] = []
    for v in data.get("violations", []):
        if isinstance(v, dict) and v.get("type"):
            violations.append(QCViolation(
                type=v.get("type", "unknown"),
                severity=v.get("severity", "warning"),
                character=v.get("character", "N/A"),
                expected=v.get("expected", ""),
                observed=v.get("observed", ""),
                message=v.get("message", ""),
            ))

    result = QCResult(shot_index=shot_index, violations=violations, passed=len(violations) == 0)

    if violations:
        logger.warning("[VISION_QC] Shot %d: %d violation(s)", shot_index, len(violations))
        for v in violations:
            logger.warning(
                "[VISION_QC]   %s (%s) — %s: expected %s, observed %s",
                v.type, v.severity, v.character, v.expected, v.observed,
            )
    else:
        logger.info("[VISION_QC] Shot %d: PASSED", shot_index)

    return result


async def validate_shot(
    image_path: str,
    shot_index: int,
    character_profiles: Dict[str, dict],
    scene_context: str = "",
) -> Optional[QCResult]:
    """
    Validate a generated b-roll image against Bible character profiles.
    Tries Vertex AI Gemini first, falls back to OpenAI GPT-4o Vision.
    """
    if not image_path or not os.path.exists(image_path):
        logger.warning("[VISION_QC] Image not found: %s", image_path)
        return None

    if not character_profiles:
        return QCResult(shot_index=shot_index, passed=True)

    gcp_project = os.getenv("GOOGLE_CLOUD_PROJECT", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    if not gcp_project and not openai_key:
        logger.info("[VISION_QC] No API credentials — skipping QC for shot %d", shot_index)
        return QCResult(shot_index=shot_index, passed=True)

    try:
        with open(image_path, "rb") as f:
            image_bytes = f.read()
    except OSError as e:
        logger.warning("[VISION_QC] Cannot read image %s: %s", image_path, e)
        return None

    prompt = _build_qc_prompt(character_profiles, scene_context)

    if gcp_project:
        return await _validate_with_gemini(image_bytes, image_path, shot_index, prompt)
    else:
        return await _validate_with_openai(image_bytes, shot_index, prompt, openai_key)


async def _validate_with_gemini(
    image_bytes: bytes,
    image_path: str,
    shot_index: int,
    prompt: str,
) -> Optional[QCResult]:
    try:
        import asyncio
        from google import genai
        from google.genai import types

        mime_type = "image/jpeg"
        lower = image_path.lower()
        if lower.endswith(".png"):
            mime_type = "image/png"
        elif lower.endswith(".webp"):
            mime_type = "image/webp"

        client = genai.Client()
        response = await asyncio.to_thread(
            client.models.generate_content,
            model="gemini-2.5-flash",
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                types.Part.from_text(text=prompt),
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )
        data = json.loads(response.text)
        return _parse_violations(data, shot_index)
    except Exception as e:
        logger.warning("[VISION_QC] Gemini validation failed for shot %d: %s", shot_index, e)
        openai_key = os.getenv("OPENAI_API_KEY", "")
        if openai_key:
            import base64
            return await _validate_with_openai(image_bytes, shot_index, prompt, openai_key)
        return None


async def _validate_with_openai(
    image_bytes: bytes,
    shot_index: int,
    prompt: str,
    api_key: str,
) -> Optional[QCResult]:
    try:
        import asyncio
        import base64
        from openai import AsyncOpenAI

        img_b64 = base64.b64encode(image_bytes).decode()
        client = AsyncOpenAI(api_key=api_key)
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{img_b64}"},
                    },
                    {"type": "text", "text": prompt},
                ],
            }],
            max_tokens=512,
        )

        text = (response.choices[0].message.content or "").strip()
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if not match:
            return None

        data = json.loads(match.group(0))
        return _parse_violations(data, shot_index)
    except Exception as e:
        logger.warning("[VISION_QC] OpenAI validation failed for shot %d: %s", shot_index, e)
        return None
