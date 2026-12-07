from fastapi import APIRouter, Depends

from app.auth import require_pin
from app.schemas import ActionResponse, VolumeRequest, VolumeResponse
from app.services import linux_ctrl

router = APIRouter(prefix="/api/media", tags=["media"], dependencies=[Depends(require_pin)])


@router.post("/play-pause", response_model=ActionResponse)
def play_pause() -> ActionResponse:
    linux_ctrl.media_play_pause()
    return ActionResponse(action="play-pause")


@router.post("/next", response_model=ActionResponse)
def next_track() -> ActionResponse:
    linux_ctrl.media_next()
    return ActionResponse(action="next")


@router.post("/prev", response_model=ActionResponse)
def previous_track() -> ActionResponse:
    linux_ctrl.media_previous()
    return ActionResponse(action="prev")


@router.post("/volume", response_model=VolumeResponse)
def set_volume(payload: VolumeRequest) -> VolumeResponse:
    linux_ctrl.adjust_volume(payload.delta)
    return VolumeResponse(delta=payload.delta)


@router.post("/mute", response_model=ActionResponse)
def toggle_mute() -> ActionResponse:
    linux_ctrl.toggle_mute()
    return ActionResponse(action="mute")

