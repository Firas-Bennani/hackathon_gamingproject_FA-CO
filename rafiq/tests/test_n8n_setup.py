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


# ---------------------------------------------------------------- decision #66: the key is found whatever the .env shape
import os  # noqa: E402

import pytest  # noqa: E402

sys.path.insert(0, str(ROOT / "rafiq"))
import envload  # noqa: E402

FAKE = "sk-ant-api03-FAKE-KEY-for-tests-only-0123456789"


@pytest.mark.parametrize("name,content,encoding", [
    ("utf8", f"A=1\nANTHROPIC_N8N_KEY={FAKE}\n", "utf-8"),
    ("utf8_bom", f"ANTHROPIC_N8N_KEY={FAKE}\nB=2\n", "utf-8-sig"),
    ("utf16_notepad", f"A=1\r\nANTHROPIC_N8N_KEY={FAKE}\r\n", "utf-16"),          # Notepad "Unicode" (BOM)
    ("utf16_le_no_bom", f"A=1\nANTHROPIC_N8N_KEY={FAKE}\n", "utf-16-le"),
    ("crlf", f"A=1\r\nANTHROPIC_N8N_KEY={FAKE}\r\n", "utf-8"),
    ("double_quotes", f'ANTHROPIC_N8N_KEY="{FAKE}"\n', "utf-8"),
    ("single_quotes", f"ANTHROPIC_N8N_KEY='{FAKE}'\n", "utf-8"),
    ("spaces", f"  ANTHROPIC_N8N_KEY = {FAKE}   \n", "utf-8"),
    ("blank_and_comment_lines", f"\n\n# key for n8n\n\nANTHROPIC_N8N_KEY={FAKE}\n\n", "utf-8"),
    ("export_prefix", f"export ANTHROPIC_N8N_KEY={FAKE}\n", "utf-8"),
    ("duplicate_empty_after", f"ANTHROPIC_N8N_KEY={FAKE}\nANTHROPIC_N8N_KEY=\n", "utf-8"),
    ("duplicate_empty_before", f"ANTHROPIC_N8N_KEY=\nANTHROPIC_N8N_KEY={FAKE}\n", "utf-8"),
])
def test_key_found_for_every_env_shape(tmp_path, monkeypatch, name, content, encoding):
    p = tmp_path / ".env"
    p.write_bytes(content.encode(encoding))
    monkeypatch.delenv("ANTHROPIC_N8N_KEY", raising=False)
    envload.load_env(p)
    assert os.environ["ANTHROPIC_N8N_KEY"] == FAKE, name
    assert envload.is_set("ANTHROPIC_N8N_KEY")


def test_empty_variable_in_terminal_does_not_hide_env_file(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text(f"ANTHROPIC_N8N_KEY={FAKE}\n", encoding="utf-8")
    monkeypatch.setenv("ANTHROPIC_N8N_KEY", "")          # e.g. $env:ANTHROPIC_N8N_KEY="" in PowerShell
    envload.load_env(p)
    assert os.environ["ANTHROPIC_N8N_KEY"] == FAKE


def test_setup_script_checks_the_variable_name_not_the_value(tmp_path, monkeypatch, capsys):
    """The bug: is_set(<the key value>) looked for an env var NAMED like the key -> always 'missing'."""
    p = tmp_path / ".env"
    p.write_text(f"ANTHROPIC_N8N_KEY={FAKE}\n", encoding="utf-8")
    monkeypatch.setenv("RELOOP_ENV_FILE", str(p))
    monkeypatch.delenv("ANTHROPIC_N8N_KEY", raising=False)
    monkeypatch.setattr(s, "n8n_running", lambda: True)   # stop right after the key check (no CLI call)
    assert s.main() == 3                                  # 3 = "n8n is running", i.e. the key WAS found
    out = capsys.readouterr()
    assert "missing" not in out.err and FAKE not in out.out + out.err
    monkeypatch.setenv("ANTHROPIC_N8N_KEY", "")
    p.write_text("ANTHROPIC_N8N_KEY=\n", encoding="utf-8")
    assert s.main() == 2                                  # truly missing -> clear message, exit 2
