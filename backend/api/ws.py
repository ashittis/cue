"""
WebSocket endpoint for real-time processing progress.
Clients connect to /ws/{video_id} and receive status updates.
"""

import uuid
import asyncio
import json
from typing import Dict, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["websocket"])

# video_id -> set of connected websockets
_connections: Dict[str, Set[WebSocket]] = {}


@router.websocket("/ws/{video_id}")
async def video_ws(websocket: WebSocket, video_id: str):
    await websocket.accept()

    if video_id not in _connections:
        _connections[video_id] = set()
    _connections[video_id].add(websocket)

    try:
        while True:
            # Keep alive — client can send pings
            data = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
            if data == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        _connections.get(video_id, set()).discard(websocket)


async def broadcast(video_id: str, payload: dict):
    """Send a message to all clients watching a video's progress."""
    sockets = _connections.get(str(video_id), set())
    dead = set()
    msg = json.dumps(payload)
    for ws in sockets:
        try:
            await ws.send_text(msg)
        except Exception:
            dead.add(ws)
    for ws in dead:
        sockets.discard(ws)


async def broadcast_progress(video_id: str, step: str, status: str, detail: str = ""):
    await broadcast(str(video_id), {
        "type": "progress",
        "step": step,
        "status": status,
        "detail": detail,
    })
