import subprocess
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize(
    ("route", "expected_action", "expected_cmd"),
    [
        ("/api/media/play-pause", "play-pause", ["playerctl", "play-pause"]),
        ("/api/media/next", "next", ["playerctl", "next"]),
        ("/api/media/prev", "prev", ["playerctl", "previous"]),
        ("/api/media/mute", "mute", ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"]),
    ],
)
def test_media_action_endpoints(
    client: TestClient,
    route: str,
    expected_action: str,
    expected_cmd: list[str],
) -> None:
    completed = subprocess.CompletedProcess(args=expected_cmd, returncode=0, stdout="", stderr="")
    with patch("app.services.linux_ctrl.subprocess.run", return_value=completed) as mock_run:
        response = client.post(route)

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "action": expected_action}

    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    assert args[0] == expected_cmd
    assert kwargs["shell"] is False
    assert kwargs["check"] is True


@pytest.mark.parametrize("delta", ["+5%", "-5%", "+10%", "-10%"])
def test_volume_accepts_allowlisted_deltas(client: TestClient, delta: str) -> None:
    expected_cmd = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", delta]
    completed = subprocess.CompletedProcess(args=expected_cmd, returncode=0, stdout="", stderr="")
    with patch("app.services.linux_ctrl.subprocess.run", return_value=completed) as mock_run:
        response = client.post("/api/media/volume", json={"delta": delta})

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "action": "volume", "delta": delta}

    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    assert args[0] == expected_cmd
    assert kwargs["shell"] is False
    assert kwargs["check"] is True


@pytest.mark.parametrize(
    "payload",
    [
        {"delta": "+50%"},
        {"delta": "-100%"},
        {"delta": "5%"},
        {"delta": "+0%"},
        {"delta": "+5%; id"},
        {"delta": ""},
        {"delta": 5},
        {},
        {"delta": "+5%", "extra": "forbidden"},
    ],
)
def test_volume_rejects_invalid_payloads(client: TestClient, payload: dict[str, object]) -> None:
    response = client.post("/api/media/volume", json=payload)
    assert response.status_code == 422


def test_media_missing_binary_returns_500(client: TestClient) -> None:
    with patch(
        "app.services.linux_ctrl.subprocess.run",
        side_effect=FileNotFoundError("playerctl"),
    ):
        response = client.post("/api/media/play-pause")

    assert response.status_code == 500
    assert response.json() == {"detail": "System command unavailable"}
    assert "playerctl" not in response.text


def test_media_nonzero_exit_does_not_leak_stderr(client: TestClient) -> None:
    error = subprocess.CalledProcessError(
        returncode=1,
        cmd=["playerctl", "next"],
        stderr="No players found at /run/user/1000/bus",
    )
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=error):
        response = client.post("/api/media/next")

    assert response.status_code == 500
    assert response.json() == {"detail": "System command failed"}


_DUAL_CARD_SINKS = """\
Sink #57
\tName: alsa_output.pci-0000_0d_00.6.analog-stereo
\tDescription: Built-in Audio Estéreo analógico
\tActive Port: analog-output-speaker
Sink #74
\tName: alsa_output.pci-0000_04_00.0.hdmi-stereo
\tDescription: GPU Audio Estéreo digital (HDMI)
\tActive Port: hdmi-output-0
Sink #99
\tName: auto_null
\tDescription: Dummy Output
"""

_DUAL_CARD_CARDS = """\
Card #48
\tName: alsa_card.pci-0000_04_00.0
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\toutput:hdmi-stereo: Digital Stereo (HDMI) (sinks: 1, sources: 0, priority: 5900, available: yes)
\t\toutput:hdmi-surround: Digital Surround 5.1 (HDMI) (sinks: 1, sources: 0, priority: 800, available: yes)
\t\toutput:hdmi-stereo-extra1: Digital Stereo (HDMI 2) (sinks: 1, sources: 0, priority: 5700, available: no)
\tActive Profile: output:hdmi-stereo
"""

_SINGLE_CARD_SINKS = """\
Sink #1
\tName: alsa_output.pci-0000_00_1f.3.analog-stereo
\tDescription: Built-in Audio Analog Stereo
\tActive Port: analog-output-speaker
"""

_SINGLE_CARD_CARDS = """\
Card #0
\tName: alsa_card.pci-0000_00_1f.3
\tProperties:
\t\tdevice.description = "Built-in Audio"
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\toutput:analog-stereo+input:analog-stereo: Analog Stereo Duplex (sinks: 1, sources: 1, priority: 6565, available: yes)
\t\toutput:analog-stereo: Analog Stereo Output (sinks: 1, sources: 0, priority: 6500, available: yes)
\t\toutput:hdmi-stereo: Digital Stereo (HDMI) Output (sinks: 1, sources: 0, priority: 5900, available: yes)
\t\toutput:hdmi-stereo-extra1: Digital Stereo (HDMI 2) Output (sinks: 1, sources: 0, priority: 5700, available: no)
\tActive Profile: output:analog-stereo+input:analog-stereo
"""


def test_list_audio_outputs_dual_card_uses_c_locale_and_deduplicates(client: TestClient) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        assert kwargs["env"]["LC_ALL"] == "C"  # type: ignore[index]
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_0d_00.6.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_CARDS, stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.get("/api/media/audio-outputs")

    assert response.status_code == 200
    outputs = response.json()["outputs"]
    assert outputs == [
        {
            "id": "sink:alsa_output.pci-0000_04_00.0.hdmi-stereo",
            "label": "GPU Audio Estéreo digital (HDMI)",
            "kind": "hdmi",
            "active": False,
        },
        {
            "id": "sink:alsa_output.pci-0000_0d_00.6.analog-stereo",
            "label": "Built-in Audio Estéreo analógico",
            "kind": "speaker",
            "active": True,
        },
    ]


def test_list_audio_outputs_single_card_exposes_available_hdmi_profile(client: TestClient) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_00_1f.3.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_CARDS, stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.get("/api/media/audio-outputs")

    assert response.status_code == 200
    outputs = response.json()["outputs"]
    assert [item["id"] for item in outputs] == [
        "profile:alsa_card.pci-0000_00_1f.3::output:hdmi-stereo",
        "sink:alsa_output.pci-0000_00_1f.3.analog-stereo",
    ]
    assert outputs[0]["kind"] == "hdmi"
    assert outputs[0]["active"] is False
    assert outputs[1]["active"] is True


def test_select_audio_sink_sets_default_and_moves_active_streams(client: TestClient) -> None:
    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        commands.append(args)
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_0d_00.6.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_CARDS, stderr="")
        if args == ["pactl", "list", "short", "sink-inputs"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="475\t57\t474\tPipeWire\nbad\tline\n480\t57\t479\n", stderr=""
            )
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    target = "sink:alsa_output.pci-0000_04_00.0.hdmi-stereo"
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.post("/api/media/audio-output", json={"id": target})

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "action": "audio-output",
        "id": target,
        "label": "GPU Audio Estéreo digital (HDMI)",
    }
    assert ["pactl", "set-default-sink", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "475", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "480", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands


def test_select_audio_profile_switches_card_and_activates_new_sink(client: TestClient) -> None:
    commands: list[list[str]] = []
    switched = False

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        nonlocal switched
        assert kwargs["shell"] is False
        commands.append(args)
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_00_1f.3.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_CARDS, stderr="")
        if args == ["pactl", "list", "short", "sinks"]:
            sink = (
                "2\talsa_output.pci-0000_00_1f.3.hdmi-stereo\n"
                if switched
                else "1\talsa_output.pci-0000_00_1f.3.analog-stereo\n"
            )
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=sink, stderr="")
        if args == ["pactl", "set-card-profile", "alsa_card.pci-0000_00_1f.3", "output:hdmi-stereo"]:
            switched = True
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")
        if args == ["pactl", "list", "short", "sink-inputs"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="12\t1\t10\n", stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    target = "profile:alsa_card.pci-0000_00_1f.3::output:hdmi-stereo"
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.post("/api/media/audio-output", json={"id": target})

    assert response.status_code == 200
    assert ["pactl", "set-card-profile", "alsa_card.pci-0000_00_1f.3", "output:hdmi-stereo"] in commands
    assert ["pactl", "set-default-sink", "alsa_output.pci-0000_00_1f.3.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "12", "alsa_output.pci-0000_00_1f.3.hdmi-stereo"] in commands


def test_select_audio_output_rejects_unlisted_or_invalid_ids(client: TestClient) -> None:
    assert client.post("/api/media/audio-output", json={"id": ""}).status_code == 422
    assert client.post("/api/media/audio-output", json={"id": "sink:x", "extra": 1}).status_code == 422

    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(args)
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        resp = client.post("/api/media/audio-output", json={"id": "sink:evil;rm -rf /"})

    assert resp.status_code == 404
    assert resp.json() == {"detail": "Audio output not found"}
    assert not any(cmd[1] in {"set-default-sink", "set-card-profile"} for cmd in commands)


def test_audio_outputs_missing_pactl_returns_generic_500(client: TestClient) -> None:
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=FileNotFoundError("pactl")):
        resp = client.get("/api/media/audio-outputs")
    assert resp.status_code == 500
    assert resp.json() == {"detail": "System command unavailable"}
    assert "pactl" not in resp.text


_DUAL_CARD_SINKS = """\
Sink #57
\tName: alsa_output.pci-0000_0d_00.6.analog-stereo
\tDescription: Built-in Audio Estéreo analógico
\tActive Port: analog-output-speaker
Sink #74
\tName: alsa_output.pci-0000_04_00.0.hdmi-stereo
\tDescription: GPU Audio Estéreo digital (HDMI)
\tActive Port: hdmi-output-0
Sink #99
\tName: auto_null
\tDescription: Dummy Output
"""

_DUAL_CARD_CARDS = """\
Card #48
\tName: alsa_card.pci-0000_04_00.0
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\toutput:hdmi-stereo: Digital Stereo (HDMI) (sinks: 1, sources: 0, priority: 5900, available: yes)
\t\toutput:hdmi-surround: Digital Surround 5.1 (HDMI) (sinks: 1, sources: 0, priority: 800, available: yes)
\t\toutput:hdmi-stereo-extra1: Digital Stereo (HDMI 2) (sinks: 1, sources: 0, priority: 5700, available: no)
\tActive Profile: output:hdmi-stereo
"""

_SINGLE_CARD_SINKS = """\
Sink #1
\tName: alsa_output.pci-0000_00_1f.3.analog-stereo
\tDescription: Built-in Audio Analog Stereo
\tActive Port: analog-output-speaker
"""

_SINGLE_CARD_CARDS = """\
Card #0
\tName: alsa_card.pci-0000_00_1f.3
\tProperties:
\t\tdevice.description = "Built-in Audio"
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\toutput:analog-stereo+input:analog-stereo: Analog Stereo Duplex (sinks: 1, sources: 1, priority: 6565, available: yes)
\t\toutput:analog-stereo: Analog Stereo Output (sinks: 1, sources: 0, priority: 6500, available: yes)
\t\toutput:hdmi-stereo: Digital Stereo (HDMI) Output (sinks: 1, sources: 0, priority: 5900, available: yes)
\t\toutput:hdmi-stereo-extra1: Digital Stereo (HDMI 2) Output (sinks: 1, sources: 0, priority: 5700, available: no)
\tActive Profile: output:analog-stereo+input:analog-stereo
"""


def test_list_audio_outputs_dual_card_uses_c_locale_and_deduplicates(client: TestClient) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        assert kwargs["env"]["LC_ALL"] == "C"  # type: ignore[index]
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_0d_00.6.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_CARDS, stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.get("/api/media/audio-outputs")

    assert response.status_code == 200
    outputs = response.json()["outputs"]
    assert outputs == [
        {
            "id": "sink:alsa_output.pci-0000_04_00.0.hdmi-stereo",
            "label": "GPU Audio Estéreo digital (HDMI)",
            "kind": "hdmi",
            "active": False,
        },
        {
            "id": "sink:alsa_output.pci-0000_0d_00.6.analog-stereo",
            "label": "Built-in Audio Estéreo analógico",
            "kind": "speaker",
            "active": True,
        },
    ]


def test_list_audio_outputs_single_card_exposes_available_hdmi_profile(client: TestClient) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_00_1f.3.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_CARDS, stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.get("/api/media/audio-outputs")

    assert response.status_code == 200
    outputs = response.json()["outputs"]
    assert [item["id"] for item in outputs] == [
        "profile:alsa_card.pci-0000_00_1f.3::output:hdmi-stereo",
        "sink:alsa_output.pci-0000_00_1f.3.analog-stereo",
    ]
    assert outputs[0]["kind"] == "hdmi"
    assert outputs[0]["active"] is False
    assert outputs[1]["active"] is True


def test_select_audio_sink_sets_default_and_moves_active_streams(client: TestClient) -> None:
    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        commands.append(args)
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_0d_00.6.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_CARDS, stderr="")
        if args == ["pactl", "list", "short", "sink-inputs"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="475\t57\t474\tPipeWire\nbad\tline\n480\t57\t479\n", stderr=""
            )
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    target = "sink:alsa_output.pci-0000_04_00.0.hdmi-stereo"
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.post("/api/media/audio-output", json={"id": target})

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "action": "audio-output",
        "id": target,
        "label": "GPU Audio Estéreo digital (HDMI)",
    }
    assert ["pactl", "set-default-sink", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "475", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "480", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands


def test_select_audio_profile_switches_card_and_activates_new_sink(client: TestClient) -> None:
    commands: list[list[str]] = []
    switched = False

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        nonlocal switched
        assert kwargs["shell"] is False
        commands.append(args)
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_00_1f.3.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_CARDS, stderr="")
        if args == ["pactl", "list", "short", "sinks"]:
            sink = (
                "2\talsa_output.pci-0000_00_1f.3.hdmi-stereo\n"
                if switched
                else "1\talsa_output.pci-0000_00_1f.3.analog-stereo\n"
            )
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=sink, stderr="")
        if args == ["pactl", "set-card-profile", "alsa_card.pci-0000_00_1f.3", "output:hdmi-stereo"]:
            switched = True
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")
        if args == ["pactl", "list", "short", "sink-inputs"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="12\t1\t10\n", stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    target = "profile:alsa_card.pci-0000_00_1f.3::output:hdmi-stereo"
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.post("/api/media/audio-output", json={"id": target})

    assert response.status_code == 200
    assert ["pactl", "set-card-profile", "alsa_card.pci-0000_00_1f.3", "output:hdmi-stereo"] in commands
    assert ["pactl", "set-default-sink", "alsa_output.pci-0000_00_1f.3.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "12", "alsa_output.pci-0000_00_1f.3.hdmi-stereo"] in commands


def test_select_audio_output_rejects_unlisted_or_invalid_ids(client: TestClient) -> None:
    assert client.post("/api/media/audio-output", json={"id": ""}).status_code == 422
    assert client.post("/api/media/audio-output", json={"id": "sink:x", "extra": 1}).status_code == 422

    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(args)
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        resp = client.post("/api/media/audio-output", json={"id": "sink:evil;rm -rf /"})

    assert resp.status_code == 404
    assert resp.json() == {"detail": "Audio output not found"}
    assert not any(cmd[1] in {"set-default-sink", "set-card-profile"} for cmd in commands)


def test_audio_outputs_missing_pactl_returns_generic_500(client: TestClient) -> None:
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=FileNotFoundError("pactl")):
        resp = client.get("/api/media/audio-outputs")
    assert resp.status_code == 500
    assert resp.json() == {"detail": "System command unavailable"}
    assert "pactl" not in resp.text
    assert "/run/user/1000" not in response.text


def test_volume_timeout_returns_500(client: TestClient) -> None:
    error = subprocess.TimeoutExpired(cmd=["pactl"], timeout=5)
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=error):
        response = client.post("/api/media/volume", json={"delta": "+5%"})

    assert response.status_code == 500
    assert response.json() == {"detail": "System command failed"}


_DUAL_CARD_SINKS = """\
Sink #57
\tName: alsa_output.pci-0000_0d_00.6.analog-stereo
\tDescription: Built-in Audio Estéreo analógico
\tActive Port: analog-output-speaker
Sink #74
\tName: alsa_output.pci-0000_04_00.0.hdmi-stereo
\tDescription: GPU Audio Estéreo digital (HDMI)
\tActive Port: hdmi-output-0
Sink #99
\tName: auto_null
\tDescription: Dummy Output
"""

_DUAL_CARD_CARDS = """\
Card #48
\tName: alsa_card.pci-0000_04_00.0
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\toutput:hdmi-stereo: Digital Stereo (HDMI) (sinks: 1, sources: 0, priority: 5900, available: yes)
\t\toutput:hdmi-surround: Digital Surround 5.1 (HDMI) (sinks: 1, sources: 0, priority: 800, available: yes)
\t\toutput:hdmi-stereo-extra1: Digital Stereo (HDMI 2) (sinks: 1, sources: 0, priority: 5700, available: no)
\tActive Profile: output:hdmi-stereo
"""

_SINGLE_CARD_SINKS = """\
Sink #1
\tName: alsa_output.pci-0000_00_1f.3.analog-stereo
\tDescription: Built-in Audio Analog Stereo
\tActive Port: analog-output-speaker
"""

_SINGLE_CARD_CARDS = """\
Card #0
\tName: alsa_card.pci-0000_00_1f.3
\tProperties:
\t\tdevice.description = "Built-in Audio"
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\toutput:analog-stereo+input:analog-stereo: Analog Stereo Duplex (sinks: 1, sources: 1, priority: 6565, available: yes)
\t\toutput:analog-stereo: Analog Stereo Output (sinks: 1, sources: 0, priority: 6500, available: yes)
\t\toutput:hdmi-stereo: Digital Stereo (HDMI) Output (sinks: 1, sources: 0, priority: 5900, available: yes)
\t\toutput:hdmi-stereo-extra1: Digital Stereo (HDMI 2) Output (sinks: 1, sources: 0, priority: 5700, available: no)
\tActive Profile: output:analog-stereo+input:analog-stereo
"""


def test_list_audio_outputs_dual_card_uses_c_locale_and_deduplicates(client: TestClient) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        assert kwargs["env"]["LC_ALL"] == "C"  # type: ignore[index]
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_0d_00.6.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_CARDS, stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.get("/api/media/audio-outputs")

    assert response.status_code == 200
    outputs = response.json()["outputs"]
    assert outputs == [
        {
            "id": "sink:alsa_output.pci-0000_04_00.0.hdmi-stereo",
            "label": "GPU Audio Estéreo digital (HDMI)",
            "kind": "hdmi",
            "active": False,
        },
        {
            "id": "sink:alsa_output.pci-0000_0d_00.6.analog-stereo",
            "label": "Built-in Audio Estéreo analógico",
            "kind": "speaker",
            "active": True,
        },
    ]


def test_list_audio_outputs_single_card_exposes_available_hdmi_profile(client: TestClient) -> None:
    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_00_1f.3.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_CARDS, stderr="")
        raise AssertionError(f"Unexpected command: {args}")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.get("/api/media/audio-outputs")

    assert response.status_code == 200
    outputs = response.json()["outputs"]
    assert [item["id"] for item in outputs] == [
        "profile:alsa_card.pci-0000_00_1f.3::output:hdmi-stereo",
        "sink:alsa_output.pci-0000_00_1f.3.analog-stereo",
    ]
    assert outputs[0]["kind"] == "hdmi"
    assert outputs[0]["active"] is False
    assert outputs[1]["active"] is True


def test_select_audio_sink_sets_default_and_moves_active_streams(client: TestClient) -> None:
    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs["shell"] is False
        commands.append(args)
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_0d_00.6.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_CARDS, stderr="")
        if args == ["pactl", "list", "short", "sink-inputs"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="475\t57\t474\tPipeWire\nbad\tline\n480\t57\t479\n", stderr=""
            )
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    target = "sink:alsa_output.pci-0000_04_00.0.hdmi-stereo"
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.post("/api/media/audio-output", json={"id": target})

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "action": "audio-output",
        "id": target,
        "label": "GPU Audio Estéreo digital (HDMI)",
    }
    assert ["pactl", "set-default-sink", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "475", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "480", "alsa_output.pci-0000_04_00.0.hdmi-stereo"] in commands


def test_select_audio_profile_switches_card_and_activates_new_sink(client: TestClient) -> None:
    commands: list[list[str]] = []
    switched = False

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        nonlocal switched
        assert kwargs["shell"] is False
        commands.append(args)
        if args == ["pactl", "get-default-sink"]:
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout="alsa_output.pci-0000_00_1f.3.analog-stereo\n", stderr=""
            )
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_SINKS, stderr="")
        if args == ["pactl", "list", "cards"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_SINGLE_CARD_CARDS, stderr="")
        if args == ["pactl", "list", "short", "sinks"]:
            sink = (
                "2\talsa_output.pci-0000_00_1f.3.hdmi-stereo\n"
                if switched
                else "1\talsa_output.pci-0000_00_1f.3.analog-stereo\n"
            )
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=sink, stderr="")
        if args == ["pactl", "set-card-profile", "alsa_card.pci-0000_00_1f.3", "output:hdmi-stereo"]:
            switched = True
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")
        if args == ["pactl", "list", "short", "sink-inputs"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout="12\t1\t10\n", stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    target = "profile:alsa_card.pci-0000_00_1f.3::output:hdmi-stereo"
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        response = client.post("/api/media/audio-output", json={"id": target})

    assert response.status_code == 200
    assert ["pactl", "set-card-profile", "alsa_card.pci-0000_00_1f.3", "output:hdmi-stereo"] in commands
    assert ["pactl", "set-default-sink", "alsa_output.pci-0000_00_1f.3.hdmi-stereo"] in commands
    assert ["pactl", "move-sink-input", "12", "alsa_output.pci-0000_00_1f.3.hdmi-stereo"] in commands


def test_select_audio_output_rejects_unlisted_or_invalid_ids(client: TestClient) -> None:
    assert client.post("/api/media/audio-output", json={"id": ""}).status_code == 422
    assert client.post("/api/media/audio-output", json={"id": "sink:x", "extra": 1}).status_code == 422

    commands: list[list[str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(args)
        if args == ["pactl", "list", "sinks"]:
            return subprocess.CompletedProcess(args=args, returncode=0, stdout=_DUAL_CARD_SINKS, stderr="")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    with patch("app.services.linux_ctrl.subprocess.run", side_effect=fake_run):
        resp = client.post("/api/media/audio-output", json={"id": "sink:evil;rm -rf /"})

    assert resp.status_code == 404
    assert resp.json() == {"detail": "Audio output not found"}
    assert not any(cmd[1] in {"set-default-sink", "set-card-profile"} for cmd in commands)


def test_audio_outputs_missing_pactl_returns_generic_500(client: TestClient) -> None:
    with patch("app.services.linux_ctrl.subprocess.run", side_effect=FileNotFoundError("pactl")):
        resp = client.get("/api/media/audio-outputs")
    assert resp.status_code == 500
    assert resp.json() == {"detail": "System command unavailable"}
    assert "pactl" not in resp.text

