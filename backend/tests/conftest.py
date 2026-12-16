import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="reloop_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["MOCK_MODE"] = "0"
os.environ["N8N_BASE_URL"] = ""
# the shared .env loader fills EMPTY variables from .env: point it at a file that does not exist
os.environ["RELOOP_ENV_FILE"] = str(_TMP / "no.env")
os.environ["HEAT_LIVE"] = "0"
os.environ["DEMO_CLOCK"] = ""  # tests control time themselves (a DEMO_CLOCK in the real .env must not leak in)
os.environ["QR_SECRET"] = "test-secret"
os.environ["REQUIRE_SERVICE_KEY"] = "0"
# Chaima's model may be installed in backend/vision_model (git-ignored model.onnx): tests use an EMPTY model dir so
# results never depend on it; tests that need a model monkeypatch it (or use the real one explicitly, skip if absent).
os.environ["VISION_MODEL_DIR"] = str(_TMP / "no_vision_model")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_config  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.services.clock import set_local_now  # noqa: E402

API = "/api/v1"


@pytest.fixture()
def cfg():
    return get_config()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        r = c.post(f"{API}/admin/demo/reset")
        assert r.status_code == 200, r.text
        yield c
    set_local_now(None)
    from app.services.clock import set_demo_clock
    set_demo_clock(None)


@pytest.fixture()
def db():
    s = SessionLocal()
    yield s
    s.close()
