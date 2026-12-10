from fastapi import APIRouter, Depends, HTTPException

from app.auth import require_pin
from app.schemas import (
    AppSearchRequest,
    AppsListResponse,
    LaunchAppResponse,
    SearchAppResponse,
)
from app.services import linux_ctrl

router = APIRouter(prefix="/api/apps", tags=["apps"], dependencies=[Depends(require_pin)])


@router.get("", response_model=AppsListResponse)
def list_apps() -> AppsListResponse:
    config = linux_ctrl.load_apps_config()
    active_app_id, open_app_ids = linux_ctrl.get_browser_app_state(config.profile_dir)
    valid_ids = {entry.id for entry in config.apps}
    return AppsListResponse(
        apps=config.apps,
        active_app_id=active_app_id if active_app_id in valid_ids else None,
        open_app_ids=[app_id for app_id in open_app_ids if app_id in valid_ids],
        screen_asleep=linux_ctrl.is_screen_asleep(),
    )


@router.post("/{app_id}", response_model=LaunchAppResponse)
def launch_app(app_id: str, force: bool = False) -> LaunchAppResponse:
    config = linux_ctrl.load_apps_config()
    app_entry = next((entry for entry in config.apps if entry.id == app_id), None)
    if app_entry is None:
        raise HTTPException(status_code=404, detail="App not found")
    outcome = linux_ctrl.activate_platform(config, app_entry, force=force)
    return LaunchAppResponse(status=outcome, app_id=app_entry.id)


@router.post("/{app_id}/search", response_model=SearchAppResponse)
def search_app(app_id: str, payload: AppSearchRequest) -> SearchAppResponse:
    config = linux_ctrl.load_apps_config()
    app_entry = next((entry for entry in config.apps if entry.id == app_id), None)
    if app_entry is None:
        raise HTTPException(status_code=404, detail="App not found")
    if app_entry.search_url is None:
        raise HTTPException(status_code=400, detail="Search is not configured for this app")
    cleaned = linux_ctrl.search_platform(config, app_entry, payload.query)
    return SearchAppResponse(app_id=app_entry.id, query=cleaned)
