"""SQLAlchemy 2.x models (spec §7). String ids: seed data uses readable slugs, new rows use prefixed short uuids."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # naive UTC everywhere (SQLite-friendly)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Neighbourhood(Base):
    __tablename__ = "neighbourhoods"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80), default="Tunis")
    area: Mapped[str] = mapped_column(String(64), default="bab-souika")  # key in config.areas
    progress_pct: Mapped[float] = mapped_column(Float, default=0)
    boss_target_kg: Mapped[float] = mapped_column(Float, default=1000)
    boss_current_kg: Mapped[float] = mapped_column(Float, default=0)
    boss_defeated: Mapped[bool] = mapped_column(Boolean, default=False)


class Citizen(Base):
    __tablename__ = "citizens"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cit"))
    display_name: Mapped[str] = mapped_column(String(80))
    age_band: Mapped[str] = mapped_column(String(10))  # minor | adult
    neighbourhood_id: Mapped[str] = mapped_column(ForeignKey("neighbourhoods.id"))
    points: Mapped[int] = mapped_column(Integer, default=0)
    streak_days: Mapped[int] = mapped_column(Integer, default=0)
    last_sort_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Worker(Base):
    __tablename__ = "workers"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("wrk"))
    name: Mapped[str] = mapped_column(String(80))
    display_name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(32))
    language: Mapped[str] = mapped_column(String(10), default="darija")  # darija | fr | en
    role: Mapped[str] = mapped_column(String(16))  # collector | rider | micropoint
    coop_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    level: Mapped[int] = mapped_column(Integer, default=1)
    qr_card_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    emergency_contact_phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    consent_voice: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_gps: Mapped[bool] = mapped_column(Boolean, default=False)
    is_adult: Mapped[bool] = mapped_column(Boolean, default=True)
    has_smartphone: Mapped[bool] = mapped_column(Boolean, default=False)
    available_today: Mapped[bool] = mapped_column(Boolean, default=False)
    last_known_area: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class Partner(Base):
    __tablename__ = "partners"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    type: Mapped[str] = mapped_column(String(32))  # recycler | association | micro-point | composter | factory
    materials_accepted: Mapped[list] = mapped_column(JSON, default=list)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    city: Mapped[str] = mapped_column(String(80), default="Tunis")
    todo: Mapped[bool] = mapped_column(Boolean, default=False)  # placeholder data, TEAM must replace
    operator_worker_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # micro-point keeper


class Scan(Base):
    __tablename__ = "scans"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("scan"))
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.id"))
    material: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[float] = mapped_column(Float, default=0)
    image_phash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="ok")  # ok | duplicate | capped
    sorted_bin: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    sort_correct: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    sort_time_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bag_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Bag(Base):
    __tablename__ = "bags"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("bag"))
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.id"))
    neighbourhood_id: Mapped[str] = mapped_column(String(64))
    items: Mapped[dict] = mapped_column(JSON, default=dict)  # material -> count
    correct_count: Mapped[int] = mapped_column(Integer, default=0)
    handover_type: Mapped[str] = mapped_column(String(12))  # pickup | micropoint
    pickup_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pickup_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    medina_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(12), default="waiting")  # waiting | assigned | collected | rejected
    quality_ok: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    est_kg: Mapped[float] = mapped_column(Float, default=0)
    mission_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    collected_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    collected_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Mission(Base):
    __tablename__ = "missions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("mis"))
    type: Mapped[str] = mapped_column(String(12), default="collection")  # collection | delivery
    worker_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # offered | accepted | in_progress | paused | completed | delivered_verified | needs_review
    status: Mapped[str] = mapped_column(String(24), default="offered")
    paused_from: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)  # status before heat pause
    neighbourhood_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    area: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    bag_ids: Mapped[list] = mapped_column(JSON, default=list)
    from_partner_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    to_partner_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    scheduled_start: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)  # local time
    scheduled_end: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    est_kg: Mapped[dict] = mapped_column(JSON, default=dict)  # material -> kg
    route_km: Mapped[float] = mapped_column(Float, default=0)
    stops: Mapped[int] = mapped_column(Integer, default=0)
    medina_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    price_quote_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    start_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # only with GPS consent
    start_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    collab_order_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # collaborator platform order


class PriceQuote(Base):
    __tablename__ = "price_quotes"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pq"))
    mission_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(12), default="estimate")  # estimate | final
    breakdown: Mapped[list] = mapped_column(JSON, default=list)
    total: Mapped[float] = mapped_column(Float)
    worker_share: Mapped[float] = mapped_column(Float)
    social: Mapped[float] = mapped_column(Float)
    equipment: Mapped[float] = mapped_column(Float)
    platform: Mapped[float] = mapped_column(Float)
    floor_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Weighing(Base):
    __tablename__ = "weighings"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("wgh"))
    mission_id: Mapped[str] = mapped_column(String(64))
    material: Mapped[str] = mapped_column(String(16))
    kg: Mapped[float] = mapped_column(Float)
    weighed_by: Mapped[str] = mapped_column(String(12), default="worker")  # worker | partner
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pay"))
    mission_id: Mapped[str] = mapped_column(String(64))
    worker_id: Mapped[str] = mapped_column(String(64))
    amount: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(8), default="cash")  # cash | wallet (planned method while due)
    status: Mapped[str] = mapped_column(String(16), default="simulated")  # due | paid (legacy simulated = paid)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)  # = when the share became due
    paid_by: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)  # partner | micropoint
    payer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class FundLedger(Base):
    __tablename__ = "fund_ledger"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("fund"))
    worker_id: Mapped[str] = mapped_column(String(64))
    fund: Mapped[str] = mapped_column(String(12))  # social | equipment
    amount: Mapped[float] = mapped_column(Float)
    mission_id: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Contest(Base):
    __tablename__ = "contests"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ctt"))
    mission_id: Mapped[str] = mapped_column(String(64))
    worker_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reason_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="open")
    reviewer_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PointsLedger(Base):
    __tablename__ = "points_ledger"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pts"))
    citizen_id: Mapped[str] = mapped_column(String(64))
    bag_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    points: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(40))
    credited: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    credited_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class HeatStatus(Base):
    __tablename__ = "heat_status"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("heat"))
    area: Mapped[str] = mapped_column(String(64))
    level: Mapped[str] = mapped_column(String(12))
    apparent_temp: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(16))  # open-meteo | admin_override | offline | n8n
    valid_from: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    valid_to: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class ShadeZone(Base):
    __tablename__ = "shade_zones"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    name_ar: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)  # how Rafiq says it (TO REVIEW)
    kind: Mapped[str] = mapped_column(String(16))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    open_hours: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class UnwellReport(Base):
    __tablename__ = "unwell_reports"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("unw"))
    worker_id: Mapped[str] = mapped_column(String(64))
    lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    severity: Mapped[str] = mapped_column(String(8))
    worker_words: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    shade_zone_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contact_alerted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class CallLog(Base):
    __tablename__ = "call_logs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("call"))
    worker_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    language: Mapped[str] = mapped_column(String(10), default="darija")
    transcript: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)            # English
    summary_darija: Mapped[Optional[str]] = mapped_column(Text, nullable=True)     # Arabic script (memory, Part B6)
    reason: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)       # inbound | morning_offer | ...
    tools_called: Mapped[list] = mapped_column(JSON, default=list)
    outcome: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    duration_s: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SupervisorAlert(Base):
    """Not in spec §7 (decision #50): what a human supervisor must see/act on, stored in the backend so it works
    without n8n. kind: unwell (wellbeing alert, Part A4) | callback (request_human_callback, Part B4)."""

    __tablename__ = "supervisor_alerts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("alrt"))
    kind: Mapped[str] = mapped_column(String(16))
    worker_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    topic: Mapped[str] = mapped_column(Text)
    urgency: Mapped[str] = mapped_column(String(10), default="normal")  # low | normal | urgent
    status: Mapped[str] = mapped_column(String(10), default="open")    # open | done
    details: Mapped[Any] = mapped_column(JSON, default=dict)
    n8n_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    done_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aud"))
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    payload: Mapped[Any] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class DeliveryVerification(Base):
    """Partner-side check of a delivered mission (photo + weights). needs_review never punishes the worker."""

    __tablename__ = "delivery_verifications"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dlv"))
    mission_id: Mapped[str] = mapped_column(String(64))
    partner_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24))  # delivered_verified | needs_review
    photo_path: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    weights: Mapped[dict] = mapped_column(JSON, default=dict)
    photo_counts: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    vision_status: Mapped[str] = mapped_column(String(16), default="unavailable")  # ok | unavailable
    coherent: Mapped[bool] = mapped_column(Boolean, default=True)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FraudFlag(Base):
    """Not in spec §7: holds flags for human review (spec §9.6)."""

    __tablename__ = "fraud_flags"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("flag"))
    kind: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details: Mapped[Any] = mapped_column(JSON, default=dict)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class NotifyRequest(Base):
    """Part F (not in spec §7): 'call me when a mission appears in <area>'. Marked notified by dispatch."""

    __tablename__ = "notify_requests"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ntf"))
    worker_id: Mapped[str] = mapped_column(String(64))
    area: Mapped[str] = mapped_column(String(64))
    until: Mapped[datetime] = mapped_column(DateTime)  # naive LOCAL time (like mission schedules)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | notified | expired
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    mission_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class CollabOrder(Base):
    """Collaborator platform (decision #67): a published NEED (the collaborator buys) or DECLARED WASTE (sells).
    Paid online (DEMO, no real money) before its missions are offered to workers."""

    __tablename__ = "collab_orders"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ord"))
    collab_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(8))  # need | waste
    source_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    material: Mapped[str] = mapped_column(String(16))
    quantity: Mapped[float] = mapped_column(Float)
    unit: Mapped[str] = mapped_column(String(8), default="kg")  # kg | item
    kg: Mapped[float] = mapped_column(Float)
    deadline: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    worker_type: Mapped[str] = mapped_column(String(12))  # collector | rider
    from_partner_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    to_partner_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="awaiting_payment")  # awaiting_payment | published | cancelled
    plan: Mapped[Any] = mapped_column(JSON, default=dict)        # missions to create (area, kg, estimate) + totals
    mission_ids: Mapped[list] = mapped_column(JSON, default=list)
    deposit_total: Mapped[float] = mapped_column(Float, default=0)
    parsed: Mapped[Any] = mapped_column(JSON, default=dict)      # what "ReMedina AI" understood
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class CollabEscrow(Base):
    """One per collaborator mission: the 20% ReMedina keeps and the 80% HELD as the worker's guarantee.
    held -> awaiting_cash (end of mission) -> cash_declared -> released (worker said yes)
                                                            -> disputed (worker said no: the hold pays the worker)."""

    __tablename__ = "collab_escrows"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("esc"))
    order_id: Mapped[str] = mapped_column(String(64))
    mission_id: Mapped[str] = mapped_column(String(64))
    collab_id: Mapped[str] = mapped_column(String(64))
    deposit: Mapped[float] = mapped_column(Float)            # = estimate total paid online
    protection: Mapped[float] = mapped_column(Float)
    equipment: Mapped[float] = mapped_column(Float)
    platform: Mapped[float] = mapped_column(Float)
    held: Mapped[float] = mapped_column(Float)               # 80% of the estimate
    status: Mapped[str] = mapped_column(String(16), default="held")
    final_total: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cash_to_pay: Mapped[Optional[float]] = mapped_column(Float, nullable=True)   # worker share of the final price
    cash_declared_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    worker_answer: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)  # yes | no
    answer_via: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)    # voice | keypad | dashboard | demo
    released_amount: Mapped[float] = mapped_column(Float, default=0)
    used_for_worker: Mapped[float] = mapped_column(Float, default=0)
    extra_due: Mapped[float] = mapped_column(Float, default=0)   # final 20% above the estimate's 20% (price went up)
    alert_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
