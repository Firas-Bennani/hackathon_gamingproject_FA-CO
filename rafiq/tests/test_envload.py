""".env loading (python-dotenv) and missing-key errors. Uses temp .env files via RELOOP_ENV_FILE; the real .env
is never read or modified, and fake key values are used so the "never print the key" check is meaningful.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "rafiq"))
import envload  # noqa: E402

FAKE_KEY = "sk-ant-test-0123456789-DO-NOT-PRINT"


@pytest.fixture
def envfile(tmp_path, monkeypatch):
    def make(text: str) -> Path:
        p = tmp_path / ".env"
        p.write_text(text, encoding="utf-8")
        monkeypatch.setenv("RELOOP_ENV_FILE", str(p))
        return p
    for k in ("ANTHROPIC_API_KEY", "GROQ_API_KEY", "RELOOP_T_QUOTED", "RELOOP_T_EXPORT", "RELOOP_T_COMMENT"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(envload, "_loaded_from", None)
    return make


def test_loads_repo_env_file_values(envfile):
    envfile(f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
    envload.load_env()
    assert os.environ["ANTHROPIC_API_KEY"] == FAKE_KEY


def test_empty_process_variable_does_not_hide_env_file(envfile, monkeypatch):
    """The reported bug: ANTHROPIC_API_KEY="" in the terminal hid the .env value (old setdefault loader)."""
    envfile(f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    envload.load_env()
    assert os.environ["ANTHROPIC_API_KEY"] == FAKE_KEY


def test_non_empty_process_variable_wins(envfile, monkeypatch):
    envfile(f"ANTHROPIC_API_KEY={FAKE_KEY}\n")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-shell")
    envload.load_env()
    assert os.environ["ANTHROPIC_API_KEY"] == "from-shell"


def test_dotenv_syntax_quotes_export_comments_bom(tmp_path, monkeypatch, envfile):
    p = tmp_path / "bom.env"
    p.write_bytes("﻿# comment\nRELOOP_T_QUOTED=\"a b\"\nexport RELOOP_T_EXPORT=x\nRELOOP_T_COMMENT=v # note\r\n"
                  .encode("utf-8"))
    monkeypatch.setenv("RELOOP_ENV_FILE", str(p))
    envload.load_env()
    assert os.environ["RELOOP_T_QUOTED"] == "a b"
    assert os.environ["RELOOP_T_EXPORT"] == "x"
    assert os.environ["RELOOP_T_COMMENT"] == "v"


def test_missing_key_message_names_key_not_values(envfile, monkeypatch, capsys):
    envfile(f"GROQ_API_KEY={FAKE_KEY}\nANTHROPIC_API_KEY=\n")
    with pytest.raises(SystemExit) as e:
        envload.require_keys(["ANTHROPIC_API_KEY", "GROQ_API_KEY"], "test")
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "ANTHROPIC_API_KEY" in err and "Missing or empty" in err
    assert "GROQ_API_KEY" not in err.split("\n")[0]  # present -> not reported
    assert FAKE_KEY not in err


def test_placeholder_counts_as_missing(envfile):
    envfile("ANTHROPIC_API_KEY=change-me\n")
    with pytest.raises(envload.MissingKeyError) as e:
        envload.require_keys(["ANTHROPIC_API_KEY"], exit_on_missing=False)
    assert e.value.missing == ["ANTHROPIC_API_KEY"] and "change-me" not in str(e.value)


def test_missing_env_file_is_explained(tmp_path, monkeypatch):
    monkeypatch.setenv("RELOOP_ENV_FILE", str(tmp_path / "nope.env"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(envload.MissingKeyError) as e:
        envload.require_keys(["ANTHROPIC_API_KEY"], exit_on_missing=False)
    assert "FILE NOT FOUND" in str(e.value) and ".env.example" in str(e.value)


def test_brain_raises_clear_error_instead_of_sdk_auth_error(envfile):
    pytest.importorskip("anthropic")
    envfile("ANTHROPIC_API_KEY=\n")
    import brain
    with pytest.raises(envload.MissingKeyError, match="ANTHROPIC_API_KEY"):
        brain.RafiqBrain(executor=brain.ToolExecutor(brain.RafiqConfig()))


# ---- real entry points, as subprocesses started from another directory with an empty key in the environment
def _run(args, env_file: Path, cwd: Path, timeout=60):
    env = {**os.environ, "RELOOP_ENV_FILE": str(env_file), "ANTHROPIC_API_KEY": "", "GROQ_API_KEY": "",
           "AZURE_SPEECH_KEY": "", "TTS_PROVIDER": "", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=timeout, stdin=subprocess.DEVNULL)


def test_text_cli_without_key_exits_with_clear_message(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("GROQ_API_KEY=\n", encoding="utf-8")
    r = _run([str(ROOT / "rafiq" / "text_cli.py")], env_file, tmp_path)
    assert r.returncode == 2, r.stderr
    assert "ANTHROPIC_API_KEY" in r.stderr and "--fake" in r.stderr
    assert "Traceback" not in r.stderr and "Could not resolve authentication" not in r.stderr


def test_entry_point_loads_env_from_other_cwd(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(f"ANTHROPIC_API_KEY={FAKE_KEY}\n", encoding="utf-8")
    code = ("import sys, os; sys.path.insert(0, sys.argv[1]); import brain, anthropic; "
            "c = anthropic.AsyncAnthropic(); print('key-loaded' if c.api_key == os.environ['ANTHROPIC_API_KEY'] "
            "and len(c.api_key) > 10 else 'NO')")
    pytest.importorskip("anthropic")
    r = _run(["-c", code, str(ROOT / "rafiq")], env_file, tmp_path)
    assert r.stdout.strip() == "key-loaded", r.stderr
    assert FAKE_KEY not in r.stdout + r.stderr


def test_every_entry_point_calls_load_env():
    entry_points = [ROOT / "rafiq" / "text_cli.py", ROOT / "rafiq" / "bot.py", ROOT / "rafiq" / "eval" / "run_eval.py",
                    *sorted((ROOT / "scripts").glob("*.py"))]
    for p in entry_points:
        src = p.read_text(encoding="utf-8")
        assert "load_env()" in src, f"{p.name} does not load .env at startup"
        assert "_load_dotenv" not in src


def test_preserve_env_undoes_changes(monkeypatch):
    monkeypatch.setenv("RELOOP_T_KEEP", "shell")
    monkeypatch.delenv("RELOOP_T_NEW", raising=False)
    with envload.preserve_env():
        os.environ["RELOOP_T_KEEP"] = "overridden-by-library"
        os.environ["RELOOP_T_NEW"] = "added"
    assert os.environ["RELOOP_T_KEEP"] == "shell" and "RELOOP_T_NEW" not in os.environ


def test_bot_without_keys_exits_before_pipecat_starts(tmp_path):
    """pipecat.runner.run calls load_dotenv(override=True) on import; the key check must happen before it."""
    pytest.importorskip("pipecat")
    env_file = tmp_path / ".env"
    env_file.write_text("TTS_PROVIDER=edge\n", encoding="utf-8")
    r = _run([str(ROOT / "rafiq" / "bot.py")], env_file, tmp_path, timeout=120)
    assert r.returncode == 2, (r.stdout[-500:], r.stderr[-500:])
    assert "ANTHROPIC_API_KEY" in r.stderr and "GROQ_API_KEY" in r.stderr and "text_cli.py" in r.stderr
    assert "Traceback" not in r.stderr


def test_bot_import_keeps_our_env_rules(tmp_path):
    """After importing bot (and Pipecat's runner), a shell value still wins and RELOOP_ENV_FILE is honoured."""
    pytest.importorskip("pipecat")
    env_file = tmp_path / ".env"
    env_file.write_text(f"ANTHROPIC_API_KEY={FAKE_KEY}\nGROQ_API_KEY=from-file\n", encoding="utf-8")
    code = ("import sys, os; os.environ['GROQ_API_KEY'] = 'from-shell'; sys.path.insert(0, sys.argv[1]); import bot; "
            "print(os.environ['GROQ_API_KEY'], os.environ['ANTHROPIC_API_KEY'] == sys.argv[2], bot.missing_keys())")
    r = _run(["-c", code, str(ROOT / "rafiq"), FAKE_KEY], env_file, tmp_path, timeout=120)
    assert r.stdout.strip().splitlines()[-1] == "from-shell True []", r.stderr[-800:]
