"""scripts/setup_n8n_credential.py: the key goes only into a temporary file that is always deleted, never printed."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import setup_n8n_credential as s  # noqa: E402


def test_credential_file_is_deleted_and_key_never_printed(capsys):
    seen = {}

    def cli(args):
        path = Path(args.split("--input=", 1)[1])
        seen["path"] = path
        seen["content"] = json.loads(path.read_text(encoding="utf-8"))
        return NS(returncode=0, stdout="Successfully imported 1 credential.", stderr="")
    assert s.import_credential("sk-ant-TESTKEY-not-real", cli=cli)
    cred = seen["content"][0]
    assert cred["id"] == s.CRED_ID and cred["type"] == "anthropicApi" and cred["data"]["apiKey"].startswith("sk-ant")
    assert not seen["path"].exists() and ROOT not in seen["path"].parents   # temp file gone, never in the repo
    assert "TESTKEY" not in capsys.readouterr().out


def test_file_deleted_even_when_import_fails():
    seen = {}

    def cli(args):
        seen["path"] = Path(args.split("--input=", 1)[1])
        raise RuntimeError("boom")
    try:
        s.import_credential("k", cli=cli)
    except RuntimeError:
        pass
    assert not seen["path"].exists()


def test_agent_workflows_reference_the_credential_id():
    for f in ("wf_agent_heat_guardian.json", "wf_agent_wellbeing.json"):
        wf = json.loads((ROOT / "n8n" / "workflows" / f).read_text(encoding="utf-8"))
        haiku = [n for n in wf["nodes"] if n["name"] == "Claude Haiku"][0]
        assert haiku["credentials"]["anthropicApi"]["id"] == s.CRED_ID
        assert "temperature" not in haiku["parameters"]["options"]  # Haiku 5.5 rejects sampling params
