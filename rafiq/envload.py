"""Load <repo>/.env with python-dotenv and check required keys. Used by every entry point at startup.

    from envload import load_env, require_keys
    load_env()                                              # idempotent, safe to call many times
    require_keys(["ANTHROPIC_API_KEY"], purpose="Rafiq text mode")   # clear error, exit code 2

Rules:
- The .env of the repo root is used whatever the current directory is (RELOOP_ENV_FILE=<path> overrides).
- A variable already set in the process environment wins over .env, EXCEPT when it is set but EMPTY
  (IDE terminals and launchers often export ANTHROPIC_API_KEY=""): then the .env value is used. With the old
  setdefault() loader, such an empty variable hid the key and the SDK failed with "Could not resolve authentication
  method".
- Key values are never printed: messages only show the key NAME and where it was looked for.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from contextlib import contextmanager
from typing import Iterable, Iterator

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = REPO_ROOT / ".env"


def env_path() -> Path:
    """<repo>/.env, or the file named by RELOOP_ENV_FILE (tests, alternative configs)."""
    return Path(os.environ["RELOOP_ENV_FILE"]) if os.environ.get("RELOOP_ENV_FILE") else ENV_PATH


PLACEHOLDERS = {"", "change-me", "your-key-here", "xxx", "sk-ant-...", "todo", "replace-me"}

_loaded_from: Path | None = None


class MissingKeyError(RuntimeError):
    """A required key is missing or empty (message never contains a key value)."""

    def __init__(self, missing: list[str], purpose: str = "", path: Path | None = None):
        self.missing = missing
        super().__init__(missing_keys_message(missing, purpose, path))


def file_encoding(raw: bytes) -> str:
    """UTF-16 (Notepad 'Unicode', with BOM) / UTF-8 with or without BOM (decision #66)."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    if len(raw) > 4 and raw[1:2] == b"\x00" and raw[3:4] == b"\x00":
        return "utf-16-le"  # UTF-16 LE without BOM
    return "utf-8-sig"


def read_env_file(p: Path) -> dict[str, str]:
    """Parse .env (python-dotenv rules: quotes, spaces, `export`, comments, CRLF). For a key written twice, the LAST
    NON-EMPTY value wins: a later empty duplicate (`KEY=`) never wipes a real value."""
    import io

    from dotenv.main import parse_stream

    raw = p.read_bytes()
    text = raw.decode(file_encoding(raw), errors="replace").lstrip("﻿")
    out: dict[str, str] = {}
    for b in parse_stream(io.StringIO(text)):
        if not b.key or b.value is None:
            continue
        if b.value.strip() or b.key not in out:
            out[b.key] = b.value
    return out


def load_env(path: Path | str | None = None, *, override: bool = False) -> dict[str, str]:
    """Load .env into os.environ. Returns the names (and values) read from the file. Missing file -> {}."""
    global _loaded_from
    p = Path(path) if path else env_path()
    if not p.is_file():
        return {}
    values = read_env_file(p)
    for k, v in values.items():
        if override or not os.environ.get(k):  # unset OR empty in the process -> take the .env value
            if v != "" or k not in os.environ:
                os.environ[k] = v
    _loaded_from = p
    return values


@contextmanager
def preserve_env() -> Iterator[None]:
    """Undo os.environ changes made inside the block.

    pipecat.runner.run calls load_dotenv(override=True) at import time: it finds <repo>/.env by walking up from
    .venv-voice and OVERRIDES the process environment (shell values, RELOOP_ENV_FILE). We keep our rules instead.
    """
    before = dict(os.environ)
    try:
        yield
    finally:
        for k in set(os.environ) - set(before):
            del os.environ[k]
        for k, v in before.items():
            if os.environ.get(k) != v:
                os.environ[k] = v


def is_set(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() not in PLACEHOLDERS


def missing_keys(names: Iterable[str]) -> list[str]:
    return [n for n in names if not is_set(n)]


def missing_keys_message(missing: list[str], purpose: str = "", path: Path | None = None) -> str:
    p = path or env_path()
    where = f"{p}" if p.is_file() else f"{p} (FILE NOT FOUND: copy .env.example to .env)"
    lines = [f"Missing or empty key(s){' for ' + purpose if purpose else ''}: {', '.join(missing)}",
             f"  looked in: process environment, then {where}"]
    for n in missing:
        lines.append(f"  add a line   {n}=<your key>   to .env (no quotes needed, no spaces around '=')")
    return "\n".join(lines)


def require_keys(names: Iterable[str], purpose: str = "", *, exit_on_missing: bool = True,
                 hint: str = "") -> None:
    """Load .env (if not yet) and stop with a clear message when a key is missing. Never prints values."""
    if _loaded_from is None:
        load_env()
    missing = missing_keys(names)
    if not missing:
        return
    if not exit_on_missing:
        raise MissingKeyError(missing, purpose)
    print("ERROR: " + missing_keys_message(missing, purpose) + (f"\n{hint}" if hint else ""), file=sys.stderr)
    sys.exit(2)
