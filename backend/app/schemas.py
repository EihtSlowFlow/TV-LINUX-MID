from typing import Annotated, Literal, Union, get_args
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

VolumeDelta = Literal["+5%", "-5%", "+10%", "-10%"]
ALLOWED_VOLUME_DELTAS: frozenset[str] = frozenset(get_args(VolumeDelta))

PerformancePreset = Literal["eco", "balanced", "performance"]
PerformanceMode = Literal["auto", "eco", "balanced", "performance"]

MouseButton = Literal["left", "right", "middle", "double"]
ALLOWED_MOUSE_BUTTONS: frozenset[str] = frozenset(get_args(MouseButton))

InputKey = Literal[
    "up",
    "down",
    "left",
    "right",
    "enter",
    "escape",
    "backspace",
    "tab",
    "space",
    "fullscreen",
    "back",
    "seek_back",
    "seek_forward",
]
ALLOWED_INPUT_KEYS: frozenset[str] = frozenset(get_args(InputKey))

MAX_POINTER_DELTA = 300
MAX_SCROLL_TICKS = 10
MAX_TYPE_TEXT_LENGTH = 200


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


def validate_search_url_template(value: str | None) -> str | None:
    """Validate an optional http(s) search URL template containing a single {query} token."""
    if value is None:
        return None
    if not value or _contains_whitespace_or_control(value):
        raise ValueError("search_url must contain no whitespace or control characters")
    if value.count("{query}") != 1:
        raise ValueError("search_url must contain exactly one '{query}' placeholder")
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("search_url must start with http:// or https:// and include a host")
    if "{" in parsed.netloc or "}" in parsed.netloc:
        raise ValueError("search_url must not place '{query}' inside the hostname")
    validate_http_url(value.replace("{query}", "sample", 1))
    return value


class AppEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$", max_length=64)
    name: str = Field(min_length=1, max_length=100)
    url: str
    search_url: str | None = None
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")

    @field_validator("url")
    @classmethod
    def check_url(cls, value: str) -> str:
        return validate_http_url(value)

    @field_validator("search_url")
    @classmethod
    def check_search_url(cls, value: str | None) -> str | None:
        return validate_search_url_template(value)


class AppsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    browser_bin: str
    profile_dir: str = Field(min_length=1)
    performance_preset: PerformanceMode = "auto"
    max_open_apps: int | None = Field(default=None, ge=1, le=8)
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


class AuthStatusResponse(BaseModel):
    status: Literal["ok"] = "ok"
    pin_required: bool


class PinVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pin: str = Field(min_length=1, max_length=64)


class AppsListResponse(BaseModel):
    status: Literal["ok"] = "ok"
    apps: list[AppEntry]
    active_app_id: str | None = None
    open_app_ids: list[str] = Field(default_factory=list)
    screen_asleep: bool = False


class PerformanceStatusResponse(BaseModel):
    status: Literal["ok"] = "ok"
    configured_mode: PerformanceMode
    preset: PerformancePreset
    max_open_apps: int
    total_ram_mb: int | None
    persistent_windows: bool
    open_app_ids: list[str] = Field(default_factory=list)


class PerformanceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: PerformanceMode


class PowerSavingStatusResponse(BaseModel):
    status: Literal["ok"] = "ok"
    supported: bool
    enabled: bool | None
    has_backup: bool = False
    active_lockers: list[str] = Field(default_factory=list)


class PowerSavingUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool


class LaunchAppResponse(BaseModel):
    status: Literal["launched", "focused", "already_running"] = "launched"
    app_id: str


class AppSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=MAX_TYPE_TEXT_LENGTH)

    @field_validator("query")
    @classmethod
    def check_query(cls, value: str) -> str:
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise ValueError("query must not contain control characters")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query must not be blank")
        return cleaned


class SearchAppResponse(BaseModel):
    status: Literal["launched"] = "launched"
    app_id: str
    query: str


class VolumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delta: VolumeDelta


class ActionResponse(BaseModel):
    status: Literal["ok"] = "ok"
    action: str


def validate_input_text(value: str) -> str:
    """Validate text sent to remote keyboard typing (no control characters)."""
    if not value or len(value) > MAX_TYPE_TEXT_LENGTH:
        raise ValueError(f"text must be between 1 and {MAX_TYPE_TEXT_LENGTH} characters")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError("text must not contain control characters")
    return value


AudioOutputKind = Literal["hdmi", "bluetooth", "headphones", "speaker"]


class AudioOutput(BaseModel):
    id: str
    label: str
    kind: AudioOutputKind
    active: bool


class AudioOutputsResponse(BaseModel):
    status: Literal["ok"] = "ok"
    outputs: list[AudioOutput]


class AudioOutputRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=256)


class AudioOutputSelectResponse(ActionResponse):
    action: Literal["audio-output"] = "audio-output"
    id: str
    label: str


class VolumeResponse(ActionResponse):
    action: Literal["volume"] = "volume"
    delta: VolumeDelta


class InputStatusResponse(BaseModel):
    status: Literal["ok"] = "ok"
    session: Literal["wayland", "x11", "unknown"]
    backend: Literal["ydotool", "xdotool"] | None
    available: bool


class MouseMoveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dx: int = Field(ge=-MAX_POINTER_DELTA, le=MAX_POINTER_DELTA)
    dy: int = Field(ge=-MAX_POINTER_DELTA, le=MAX_POINTER_DELTA)


class MouseClickRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    button: MouseButton = "left"


class MouseScrollRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dy: int = Field(ge=-MAX_SCROLL_TICKS, le=MAX_SCROLL_TICKS)


class KeyPressRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: InputKey


class TextTypeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TYPE_TEXT_LENGTH)
    submit: bool = False

    @field_validator("text")
    @classmethod
    def check_text(cls, value: str) -> str:
        return validate_input_text(value)


class WsAuthMessage(PinVerifyRequest):
    type: Literal["auth"]


class WsMoveMessage(MouseMoveRequest):
    type: Literal["move"]


class WsClickMessage(MouseClickRequest):
    type: Literal["click"]


class WsScrollMessage(MouseScrollRequest):
    type: Literal["scroll"]


class WsKeyMessage(KeyPressRequest):
    type: Literal["key"]


class WsTypeMessage(TextTypeRequest):
    type: Literal["type"]


TouchpadMessage = Annotated[
    Union[
        WsAuthMessage,
        WsMoveMessage,
        WsClickMessage,
        WsScrollMessage,
        WsKeyMessage,
        WsTypeMessage,
    ],
    Field(discriminator="type"),
]

