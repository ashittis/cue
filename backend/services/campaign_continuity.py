"""
Campaign continuity — cross-video character state tracking.
Tracks costume/appearance consistency for characters across multiple videos
in the same project. File-backed (no schema change required).
"""

import json
import logging
import os
from typing import Dict, Optional

logger = logging.getLogger(__name__)


def _state_path(project_id: str) -> str:
    from utils.config import settings
    return os.path.join(settings.UPLOAD_DIR, "projects", str(project_id), "continuity.json")


def _load_state(project_id: str) -> Dict[str, dict]:
    path = _state_path(project_id)
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.warning("[continuity] Load failed for project %s: %s", project_id, e)
    return {}


def _save_state(project_id: str, state: Dict[str, dict]) -> None:
    path = _state_path(project_id)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        logger.warning("[continuity] Save failed for project %s: %s", project_id, e)


def get_continuity_note(project_id: str, character_name: str) -> str:
    """Return a continuity instruction string for prompt injection, or empty string."""
    state = _load_state(project_id)
    char_state = state.get(character_name, {})
    notes: list = []
    if char_state.get("last_costume"):
        notes.append(f"{character_name} costume continuity: {char_state['last_costume']}")
    if char_state.get("last_location"):
        notes.append(f"Last seen at: {char_state['last_location']}")
    if char_state.get("notes"):
        notes.append(char_state["notes"])
    return " | ".join(notes) if notes else ""


def update_character_state(
    project_id: str,
    character_name: str,
    costume_description: Optional[str] = None,
    location_name: Optional[str] = None,
    notes: Optional[str] = None,
) -> None:
    """Update tracked state for a character after a successful generation."""
    state = _load_state(project_id)
    char_state = state.get(character_name, {})
    if costume_description:
        char_state["last_costume"] = costume_description
    if location_name:
        char_state["last_location"] = location_name
    if notes:
        char_state["notes"] = notes
    state[character_name] = char_state
    _save_state(project_id, state)
    logger.info(
        "[continuity] Updated state for '%s' in project %s", character_name, project_id
    )


def get_all_character_states(project_id: str) -> Dict[str, dict]:
    """Return all tracked character states for a project."""
    return _load_state(project_id)


def reset_continuity(project_id: str) -> None:
    """Clear all continuity state for a project (e.g. on Bible reset)."""
    _save_state(project_id, {})
    logger.info("[continuity] Reset continuity for project %s", project_id)
