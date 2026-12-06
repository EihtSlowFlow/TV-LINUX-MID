from fastapi import APIRouter

from app.schemas import ActionResponse
from app.services import linux_ctrl

router = APIRouter(prefix="/api/system", tags=["system"])


@router.post("/suspend", response_model=ActionResponse)
def suspend() -> ActionResponse:
    linux_ctrl.suspend_system()
    return ActionResponse(action="suspend")


@router.post("/poweroff", response_model=ActionResponse)
def poweroff() -> ActionResponse:
    linux_ctrl.poweroff_system()
    return ActionResponse(action="poweroff")

