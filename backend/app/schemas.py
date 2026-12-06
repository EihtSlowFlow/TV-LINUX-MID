from typing import Literal, get_args
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

VolumeDelta = Literal["+5%", "-5%", "+10%", "-10%"]
ALLOWED_VOLUME_DELTAS: frozenset[str] = frozenset(get_args(VolumeDelta))


def _contains_whitespace_or_control(value: str) -> bool:
    return any(ch.isspace() or ord(ch) < 32 for ch in value)


def validate_http_url(value: str) -> str:
    """Validate that a configured platform URL uses http(s) with a host."""
    if not value or _contains_whitespace_or_control(value):
        raise ValueError("URL must be non-empty and contain no whitespace or control characters")
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must start with http:// or https:// and include a host")
    return value


def validate_browser_bin(value: str) -> str:
    """Validate the configured browser executable name or path."""
    if not value or _contains_whitespace_or_control(value):
        raise ValueError("browser_bin must be non-empty and contain no whitespace or control characters")
    if value.startswith("-"):
        raise ValueError("browser_bin must not start with '-'")
    return value


class AppEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$", max_length=64)
    name: str = Field(min_length=1, max_length=100)
    url: str
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str) -> str:
        return validate_http_url(value)


class AppsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    browser_bin: str
    profile_dir: str = Field(min_length=1)
    apps: list[AppEntry]

    @field_validator("browser_bin")
    @classmethod
    def check_browser_bin(cls, value: str) -> str:
        return validate_browser_bin(value)

    @field_validator("profile_dir")
    @classmethod
    def check_profile_dir(cls, value: str) -> str:
        if not value.strip() or any(ord(ch) < 32 for ch in value):
            raise ValueError("profile_dir must be non-empty and contain no control characters")
        return value

    @field_validator("apps")
    @classmethod
    def check_unique_ids(cls, value: list[AppEntry]) -> list[AppEntry]:
        seen: set[str] = set()
        for entry in value:
            if entry.id in seen:
                raise ValueError(f"Duplicate app id: {entry.id}")
            seen.add(entry.id)
        return value


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class AppsListResponse(BaseModel):
    status: Literal["ok"] = "ok"
    apps: list[AppEntry]
    active_app_id: str | None = None
    screen_asleep: bool = False


class LaunchAppResponse(BaseModel):
    status: Literal["launched", "focused", "already_running"] = "launched"
    app_id: str


class VolumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delta: VolumeDelta


class ActionResponse(BaseModel):
    status: Literal["ok"] = "ok"
    action: str


class VolumeResponse(ActionResponse):
    action: Literal["volume"] = "volume"
    delta: VolumeDelta

