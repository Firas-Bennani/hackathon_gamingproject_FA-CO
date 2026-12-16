"""Pydantic v2 request bodies (responses are documented with fixture examples in OpenAPI)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Material = Literal["pet", "can", "cardboard", "glass", "organic"]
Level = Literal["normal", "warm", "dangerous", "extreme"]


class _M(BaseModel):
    model_config = ConfigDict(extra="ignore")


class CitizenIn(_M):
    display_name: str = Field(..., examples=["Yasmine"], max_length=80)
    age_band: Literal["minor", "adult"] = Field(..., examples=["minor"])
    neighbourhood_id: str = Field(..., examples=["bab-souika"])


class ScanIn(_M):
    citizen_id: str = Field(..., examples=["cit-yasmine"])
    material: Material = Field(..., examples=["pet"])
    confidence: float = Field(..., ge=0, le=1, examples=[0.93])
    image_phash: Optional[str] = Field(None, examples=["f0e1d2c3b4a59687"])


class SortIn(_M):
    chosen_bin: Material = Field(..., examples=["pet"], description="bin chosen in the mini-game (= material name)")
    time_ms: int = Field(..., ge=0, examples=[1850])


class BagIn(_M):
    citizen_id: str = Field(..., examples=["cit-yasmine"])
    scan_ids: list[str] = Field(..., min_length=1, examples=[["scan_0a1b2c3d4e"]])
    handover_type: Literal["pickup", "micropoint"] = Field(..., examples=["pickup"])
    lat: Optional[float] = Field(None, examples=[36.8049])
    lon: Optional[float] = Field(None, examples=[10.1687])
    medina_flag: bool = Field(False, examples=[True])


class BagConfirmIn(_M):
    worker_id: str = Field(..., examples=["w-am-salah"])
    quality_ok: bool = Field(True, examples=[True])


class QRIssueIn(_M):
    subject_type: Literal["bag", "worker"] = Field(..., examples=["bag"])
    subject_id: str = Field(..., examples=["bag-yasmine"])


class QRValidateIn(_M):
    token: str = Field(..., examples=["eyJ0IjoiYmFnIiwiaWQiOiJiYWcteWFzbWluZSIsImV4cCI6MTc2NTgwMDAwMH0.sig"])
    scanner_worker_id: str = Field(..., examples=["w-am-salah"])


class WorkerRef(_M):
    worker_id: Optional[str] = Field(None, examples=["w-am-salah"])


class StartIn(_M):
    worker_id: Optional[str] = Field(None, examples=["w-am-salah"])
    lat: Optional[float] = Field(None, examples=[36.8046])
    lon: Optional[float] = Field(None, examples=[10.1690])


class WeighIn(_M):
    material: Material = Field(..., examples=["pet"])
    kg: float = Field(..., gt=0, examples=[8.4])
    weighed_by: Literal["worker", "partner"] = Field("worker", examples=["partner"])


class ContestIn(_M):
    reason_text: str = Field(..., min_length=1, max_length=2000, examples=["The weight on the scale was higher"])
    worker_id: Optional[str] = Field(None, examples=["w-am-salah"])


class AvailabilityIn(_M):
    available_today: bool = Field(..., examples=[True])
    area: Optional[str] = Field(None, examples=["bab-souika"])


class UnwellIn(_M):
    lat: Optional[float] = Field(None, examples=[36.8046])
    lon: Optional[float] = Field(None, examples=[10.1690])
    area: Optional[str] = Field(None, examples=["bab-souika"])
    severity: Literal["mild", "severe"] = Field("mild", examples=["mild"])
    worker_words: Optional[str] = Field(None, examples=["ma nhessech rou7i labes"])


class DeliveryRequest(_M):
    from_partner_id: str = Field(..., examples=["partner-factory-todo"])
    material: Material = Field(..., examples=["cardboard"])
    kg: float = Field(..., gt=0, examples=[120])
    to_partner_id: Optional[str] = None


class DispatchIn(_M):
    neighbourhood_id: Optional[str] = Field(None, examples=["bab-souika"])
    deliveries: list[DeliveryRequest] = Field(default_factory=list)


class HeatEvaluateIn(_M):
    area: str = Field("bab-souika", examples=["bab-souika"])
    apparent_temp: Optional[float] = Field(None, examples=[38.2], description="from Open-Meteo (n8n)")
    hourly_apparent_temp: Optional[list[float]] = Field(None, description="optional: max of the list is used")
    fetch: bool = Field(False, description="if no temperature is given, let the backend call Open-Meteo (needs HEAT_LIVE=1)")


class AdminHeatIn(_M):
    area: str = Field("bab-souika", examples=["bab-souika"])
    level: Level = Field(..., examples=["extreme"])
    minutes: Optional[int] = Field(None, ge=1, le=24 * 60, description="override duration (default from config)")


class ContestDecisionIn(_M):
    decision: Literal["accepted", "rejected"] = Field(..., examples=["accepted"])
    note: Optional[str] = Field(None, examples=["Scale photo checked, +2 kg PET"])
    adjusted_kg: Optional[dict[str, float]] = Field(None, description="if accepted: corrected kg per material; "
                                                    "the backend recomputes the price (never n8n)")


class ToolCall(_M):
    """Body for POST /rafiq/tools/{tool}: the tool input exactly as the LLM produced it."""

    model_config = ConfigDict(extra="allow")
