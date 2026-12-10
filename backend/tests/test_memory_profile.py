from pathlib import Path

import pytest

from app.services.memory_profile import (
    PerformanceProfile,
    get_total_ram_mb,
    preset_for_ram_mb,
    resolve_performance_profile,
)


def test_get_total_ram_mb_reads_proc_meminfo(tmp_path: Path) -> None:
    meminfo = tmp_path / "meminfo"
    meminfo.write_text(
        "MemTotal:        3985408 kB\nMemFree:          512000 kB\n",
        encoding="utf-8",
    )
    assert get_total_ram_mb(meminfo) == 3892


def test_get_total_ram_mb_handles_missing_or_malformed_file(tmp_path: Path) -> None:
    assert get_total_ram_mb(tmp_path / "missing") is None

    malformed = tmp_path / "malformed"
    malformed.write_text("MemTotal: invalid kB\n", encoding="utf-8")
    assert get_total_ram_mb(malformed) is None

    empty = tmp_path / "empty"
    empty.write_text("MemFree: 1024 kB\n", encoding="utf-8")
    assert get_total_ram_mb(empty) is None


@pytest.mark.parametrize(
    ("ram_mb", "expected"),
    [
        (None, "eco"),
        (2048, "eco"),
        (3071, "eco"),
        (3072, "balanced"),
        (3892, "balanced"),
        (6143, "balanced"),
        (6144, "performance"),
        (15800, "performance"),
    ],
)
def test_preset_for_ram_mb_thresholds(ram_mb: int | None, expected: str) -> None:
    assert preset_for_ram_mb(ram_mb) == expected


def test_resolve_performance_profile_modes_and_override(tmp_path: Path) -> None:
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:        4096000 kB\n", encoding="utf-8")

    auto_profile = resolve_performance_profile("auto", meminfo_path=meminfo)
    assert auto_profile == PerformanceProfile(
        configured_mode="auto",
        preset="balanced",
        max_open_apps=2,
        total_ram_mb=4000,
    )

    manual_profile = resolve_performance_profile("performance", meminfo_path=meminfo)
    assert manual_profile == PerformanceProfile(
        configured_mode="performance",
        preset="performance",
        max_open_apps=4,
        total_ram_mb=4000,
    )

    override_profile = resolve_performance_profile(
        "auto",
        max_open_apps_override=3,
        meminfo_path=meminfo,
    )
    assert override_profile.preset == "balanced"
    assert override_profile.max_open_apps == 3

