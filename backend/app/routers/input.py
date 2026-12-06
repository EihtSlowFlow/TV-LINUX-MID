import asyncio
import json
from urllib.parse import urlparse

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter, ValidationError

from app.schemas import (
    ActionResponse,
    InputStatusResponse,
    KeyPressRequest,
    MouseClickRequest,
    MouseScrollRequest,
    TextTypeRequest,
    TouchpadMessage,
    WsClickMessage,
    WsKeyMessage,
    WsMoveMessage,
    WsScrollMessage,
    WsTypeMessage,
)
from app.services import linux_ctrl
from app.services.linux_ctrl import CommandExecutionError, CommandNotFoundError

MAX_WS_MESSAGE_BYTES = 1024
LOCALHOST_NAMES = frozenset({"localhost", "127.0.0.1"})

_touchpad_adapter: TypeAdapter[TouchpadMessage] = TypeAdapter(TouchpadMessage)

router = APIRouter(tags=["input"])


def _is_allowed_ws_origin(websocket: WebSocket) -> bool:
    """Block cross-site WebSocket connections from external web pages."""
    origin = websocket.headers.get("origin")
    if not origin:
        return True

    parsed_origin = urlparse(origin)
    if parsed_origin.scheme not in {"http", "https"} or not parsed_origin.netloc:
        return False

    host_header = websocket.headers.get("host", "").strip()
    if not host_header:
        return False

    if parsed_origin.netloc.lower() == host_header.lower():
        return True

    # Allow cross-port localhost connections for the Vite development proxy (:5173 -> :8000)
    origin_host = (parsed_origin.hostname or "").lower()
    target_host = (urlparse(f"http://{host_header}").hostname or "").lower()
    return origin_host in LOCALHOST_NAMES and target_host in LOCALHOST_NAMES


def _dispatch_ws_message(message: TouchpadMessage) -> None:
    if isinstance(message, WsMoveMessage):
        linux_ctrl.move_pointer(message.dx, message.dy)
    elif isinstance(message, WsClickMessage):
        linux_ctrl.click_mouse(message.button)
    elif isinstance(message, WsScrollMessage):
        linux_ctrl.scroll_mouse(message.dy)
    elif isinstance(message, WsKeyMessage):
        linux_ctrl.press_key(message.key)
    elif isinstance(message, WsTypeMessage):
        linux_ctrl.type_text(message.text, submit=message.submit)


@router.get("/api/input/status", response_model=InputStatusResponse)
def input_status() -> InputStatusResponse:
    session, backend, available = linux_ctrl.get_input_status()
    return InputStatusResponse(session=session, backend=backend, available=available)


@router.post("/api/input/click", response_model=ActionResponse)
def click(payload: MouseClickRequest) -> ActionResponse:
    linux_ctrl.click_mouse(payload.button)
    return ActionResponse(action="click")


@router.post("/api/input/scroll", response_model=ActionResponse)
def scroll(payload: MouseScrollRequest) -> ActionResponse:
    linux_ctrl.scroll_mouse(payload.dy)
    return ActionResponse(action="scroll")


@router.post("/api/input/key", response_model=ActionResponse)
def key_press(payload: KeyPressRequest) -> ActionResponse:
    linux_ctrl.press_key(payload.key)
    return ActionResponse(action="key")


@router.post("/api/input/type", response_model=ActionResponse)
def type_text(payload: TextTypeRequest) -> ActionResponse:
    linux_ctrl.type_text(payload.text, submit=payload.submit)
    return ActionResponse(action="type")


@router.websocket("/ws/touchpad")
async def touchpad_websocket(websocket: WebSocket) -> None:
    if not _is_allowed_ws_origin(websocket):
        await websocket.close(code=1008)
        return

    await websocket.accept()
    try:
        while True:
            raw_text = await websocket.receive_text()
            if len(raw_text.encode("utf-8")) > MAX_WS_MESSAGE_BYTES:
                await websocket.send_json({"status": "error", "detail": "Invalid input message"})
                continue

            try:
                raw_data = json.loads(raw_text)
                message = _touchpad_adapter.validate_python(raw_data)
            except (json.JSONDecodeError, ValidationError):
                await websocket.send_json({"status": "error", "detail": "Invalid input message"})
                continue

            try:
                await asyncio.to_thread(_dispatch_ws_message, message)
            except CommandNotFoundError:
                await websocket.send_json(
                    {"status": "error", "detail": "System command unavailable"}
                )
            except CommandExecutionError:
                await websocket.send_json({"status": "error", "detail": "System command failed"})
            else:
                if not isinstance(message, (WsMoveMessage, WsScrollMessage)):
                    await websocket.send_json({"status": "ok", "type": message.type})
    except WebSocketDisconnect:
        return

