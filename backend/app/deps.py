from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from .config import get_config


def cfg() -> dict[str, Any]:
    return get_config()


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"error": f"{what}_not_found"})


def bad(code: str, status: int = 400, **extra) -> HTTPException:
    return HTTPException(status_code=status, detail={"error": code, **extra})
