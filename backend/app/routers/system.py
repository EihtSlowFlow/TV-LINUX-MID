from fastapi import APIRouter, Depends

from app.auth import require_pin
from app.schemas import ActionResponse
from app.services import linux_ctrl

router = APIRouter(prefix="/api/system", tags=["system"], dependencies=[Depends(require_pin)])


@router.post("/browser", response_model=ActionResponse)
def open_browser() -> ActionResponse:
    linux_ctrl.open_browser_full()
    return ActionResponse(action="browser")


@router.post("/standby", response_model=ActionResponse)
def standby() -> ActionResponse:
    linux_ctrl.standby_display()
    return ActionResponse(action="standby")


@router.post("/wake", response_model=ActionResponse)
def wake() -> ActionResponse:
    linux_ctrl.wake_display()
    return ActionResponse(action="wake")


@router.post("/suspend", response_model=ActionResponse)
def suspend() -> ActionResponse:
    linux_ctrl.suspend_system()
    return ActionResponse(action="suspend")


@router.post("/poweroff", response_model=ActionResponse)
def poweroff() -> ActionResponse:
    linux_ctrl.poweroff_system()
    return ActionResponse(action="poweroff")
