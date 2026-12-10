from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PerformancePreset = Literal["eco", "balanced", "performance"]
PerformanceMode = Literal["auto", "eco", "balanced", "performance"]

DEFAULT_MEMINFO_PATH = Path("/proc/meminfo")

# Thresholds account for firmware/iGPU reserved RAM (e.g. 4 GiB hosts report ~3700 MiB)
BALANCED_MIN_RAM_MB = 3072
PERFORMANCE_MIN_RAM_MB = 6144

PRESET_MAX_OPEN_APPS: dict[PerformancePreset, int] = {
    "eco": 1,
    "balanced": 2,
    "performance": 4,
}


@dataclass(frozen=True, slots=True)
class PerformanceProfile:
    configured_mode: PerformanceMode
    preset: PerformancePreset
    max_open_apps: int
    total_ram_mb: int | None


def get_total_ram_mb(meminfo_path: Path = DEFAULT_MEMINFO_PATH) -> int | None:
    """Read total physical memory in MiB from /proc/meminfo, or None if unavailable."""
    try:
        content = meminfo_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    for line in content.splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return int(parts[1]) // 1024
            return None
    return None


def preset_for_ram_mb(total_ram_mb: int | None) -> PerformancePreset:
    """Pick a conservative window retention preset based on detected host memory."""
    if total_ram_mb is None or total_ram_mb < BALANCED_MIN_RAM_MB:
        return "eco"
    if total_ram_mb < PERFORMANCE_MIN_RAM_MB:
        return "balanced"
    return "performance"


def resolve_performance_profile(
    mode: PerformanceMode = "auto",
    max_open_apps_override: int | None = None,
    meminfo_path: Path = DEFAULT_MEMINFO_PATH,
) -> PerformanceProfile:
    """Combine configured preset mode, detected host RAM, and optional explicit cap."""
    total_ram_mb = get_total_ram_mb(meminfo_path)
    resolved_preset: PerformancePreset = preset_for_ram_mb(total_ram_mb) if mode == "auto" else mode
    max_open_apps = (
        max_open_apps_override
        if max_open_apps_override is not None
        else PRESET_MAX_OPEN_APPS[resolved_preset]
    )
    return PerformanceProfile(
        configured_mode=mode,
        preset=resolved_preset,
        max_open_apps=max_open_apps,
        total_ram_mb=total_ram_mb,
    )

