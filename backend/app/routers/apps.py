from fastapi import APIRouter, HTTPException

from app.schemas import AppsListResponse, LaunchAppResponse
from app.services import linux_ctrl

router = APIRouter(prefix="/api/apps", tags=["apps"])


@router.get("", response_model=AppsListResponse)
def list_apps() -> AppsListResponse:
    config = linux_ctrl.load_apps_config()
    return AppsListResponse(apps=config.apps)


@router.post("/{app_id}", response_model=LaunchAppResponse)
def launch_app(app_id: str) -> LaunchAppResponse:
    config = linux_ctrl.load_apps_config()
    app_entry = next((entry for entry in config.apps if entry.id == app_id), None)
    if app_entry is None:
        raise HTTPException(status_code=404, detail="App not found")
    linux_ctrl.open_platform(config.browser_bin, config.profile_dir, app_entry.url)
    return LaunchAppResponse(app_id=app_entry.id)

