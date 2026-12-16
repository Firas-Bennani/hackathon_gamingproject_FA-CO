"""Neighbourhood street progress + weekly boss (collective goal)."""
from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import Neighbourhood


def add_progress(db: Session, nb: Neighbourhood, bags: int, kg: float, cfg: dict[str, Any], effects) -> None:
    step = cfg["neighbourhood"]["progress_pct_per_bag"]
    if bags:
        nb.progress_pct = min(100.0, round(nb.progress_pct + step * bags, 2))
        effects.ws(nb.id, {"type": "street_progress", "neighbourhood_id": nb.id, "progress_pct": nb.progress_pct})
    if kg:
        add_boss_kg(nb, kg, cfg, effects)


def add_boss_kg(nb: Neighbourhood, kg: float, cfg: dict[str, Any], effects) -> None:
    nb.boss_current_kg = round(min(nb.boss_target_kg, nb.boss_current_kg + kg), 3)
    effects.ws(nb.id, {"type": "boss_progress", "current_kg": nb.boss_current_kg, "target_kg": nb.boss_target_kg})
    if nb.boss_current_kg >= nb.boss_target_kg and not nb.boss_defeated:
        nb.boss_defeated = True
        effects.ws(nb.id, {"type": "boss_defeated", "reward": cfg["neighbourhood"]["boss_reward"]})
