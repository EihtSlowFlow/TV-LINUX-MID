from collections.abc import Iterator
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app
from app.services import linux_ctrl


def _block_real_subprocess(*args: object, **kwargs: object) -> object:
    raise AssertionError(f"Unmocked subprocess invocation attempted: args={args} kwargs={kwargs}")


@pytest.fixture(autouse=True)
def reset_linux_ctrl_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate in-memory active app, standby, and PIN auth state across tests."""
    monkeypatch.delenv(auth.PIN_ENV_VAR, raising=False)
    linux_ctrl.reset_runtime_state()
    auth.reset_auth_state()
    yield
    linux_ctrl.reset_runtime_state()
    auth.reset_auth_state()


@pytest.fixture(autouse=True)
def forbid_real_subprocess() -> Iterator[None]:
    """Ensure no test can ever execute a real OS command on the host machine."""
    with (
        patch("subprocess.run", side_effect=_block_real_subprocess),
        patch("subprocess.Popen", side_effect=_block_real_subprocess),
    ):
        yield


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)

