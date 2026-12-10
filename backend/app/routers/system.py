from fastapi import APIRouter, Depends, HTTPException

from app.auth import require_pin
from app.schemas import (
    ActionResponse,
    PerformanceStatusResponse,
    PerformanceUpdateRequest,
    PowerSavingStatusResponse,
    PowerSavingUpdateRequest,
)
from app.services import linux_ctrl, power_profile

router = APIRouter(prefix="/api/system", tags=["system"], dependencies=[Depends(require_pin)])


def _build_performance_response(
    result: tuple[linux_ctrl.PerformanceProfile, bool, list[str]],
) -> PerformanceStatusResponse:
    profile, persistent, open_app_ids = result
    return PerformanceStatusResponse(
        configured_mode=profile.configured_mode,
        preset=profile.preset,
        max_open_apps=profile.max_open_apps,
        total_ram_mb=profile.total_ram_mb,
        persistent_windows=persistent,
        open_app_ids=open_app_ids,
    )


@router.get("/performance", response_model=PerformanceStatusResponse)
def get_performance() -> PerformanceStatusResponse:
    return _build_performance_response(linux_ctrl.get_performance_status())


@router.post("/performance", response_model=PerformanceStatusResponse)
def set_performance(payload: PerformanceUpdateRequest) -> PerformanceStatusResponse:
    return _build_performance_response(linux_ctrl.update_performance_preset(payload.mode))


def _build_power_saving_response(
    state: power_profile.PowerSavingStatus,
) -> PowerSavingStatusResponse:
    return PowerSavingStatusResponse(
        supported=state.supported,
        enabled=state.enabled,
        has_backup=state.has_backup,
        active_lockers=state.active_lockers,
    )


@router.get("/power-saving", response_model=PowerSavingStatusResponse)
def get_power_saving() -> PowerSavingStatusResponse:
    return _build_power_saving_response(power_profile.get_power_saving_status())


@router.post("/power-saving", response_model=PowerSavingStatusResponse)
def set_power_saving(payload: PowerSavingUpdateRequest) -> PowerSavingStatusResponse:
    try:
        state = power_profile.set_power_saving(payload.enabled)
    except power_profile.PowerSavingUnsupportedError as exc:
        raise HTTPException(
            status_code=501,
            detail="Power-saving control is only supported on XFCE X11",
        ) from exc
    return _build_power_saving_response(state)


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
