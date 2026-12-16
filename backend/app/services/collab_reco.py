"""Collaborator recommendation agent (decision #67): deterministic scoring on a DEMO dataset
(seed/ai_demo/collaborators.yaml, fictional companies). No LLM, no paid API: every score is explainable.

  "who can buy your waste"      (kind=waste): companies that BUY the material   -> higher price is better
  "who can sell you your need"  (kind=need) : companies that SELL the material  -> lower price is better
score = w_distance * closeness + w_price * price_score + w_capacity * min(1, capacity / kg) + w_rating * rating / 5
Weights: config_demo.yaml collab.recommendation_weights. The reason line names the strongest factor.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import yaml

from .collab_ai import DATA_DIR
from .geo import haversine_m


@lru_cache(maxsize=1)
def companies() -> list[dict[str, Any]]:
    return yaml.safe_load((DATA_DIR / "collaborators.yaml").read_text(encoding="utf-8"))["companies"]


def company(cid: str) -> dict[str, Any] | None:
    return next((c for c in companies() if c["id"] == cid), None)


REASONS = {  # i18n keys (dashboard/i18n.json reco_reason_*), English kept for the API / CSV
    "distance": "closest with {mat} capacity",
    "price_buy": "best price paid for {mat}",
    "price_sell": "cheapest {mat}",
    "capacity": "enough capacity for {kg} kg",
    "rating": "best rated partner for {mat}",
}


def recommend(material: str, kind: str, kg: float, lat: float, lon: float, cfg: dict[str, Any],
              top: int = 3) -> list[dict[str, Any]]:
    side = "buys" if kind == "waste" else "sells"
    w = cfg.get("collab", {}).get("recommendation_weights", {})
    wd, wp, wc, wr = (float(w.get(k, v)) for k, v in
                      (("distance", 0.35), ("price", 0.25), ("capacity", 0.25), ("rating", 0.15)))
    max_km = float(cfg.get("collab", {}).get("recommendation_max_km", 40))
    cands = [c for c in companies() if material in (c.get(side) or {})]
    if not cands:
        return []
    prices = [float(c[side][material]["price"]) for c in cands]
    pmin, pmax = min(prices), max(prices)
    out = []
    for c in cands:
        offer = c[side][material]
        km = haversine_m(lat, lon, c["lat"], c["lon"]) / 1000
        closeness = max(0.0, 1 - km / max_km)
        p = float(offer["price"])
        if pmax == pmin:
            price_score = 1.0
        elif kind == "waste":
            price_score = (p - pmin) / (pmax - pmin)      # the buyer who pays most
        else:
            price_score = (pmax - p) / (pmax - pmin)      # the seller who asks least
        capacity_score = min(1.0, float(offer["capacity_kg_week"]) / kg) if kg > 0 else 1.0
        rating_score = float(c.get("rating", 0)) / 5
        parts = {"distance": wd * closeness, "price": wp * price_score, "capacity": wc * capacity_score,
                 "rating": wr * rating_score}
        score = sum(parts.values())
        out.append({
            "company_id": c["id"], "name": c["name"], "city": c["city"], "lat": c["lat"], "lon": c["lon"],
            "distance_km": round(km, 1), "price_tnd_per_kg": p, "capacity_kg_week": offer["capacity_kg_week"],
            "rating": c.get("rating"), "score": round(score, 3),
            "parts": {k: round(v, 3) for k, v in parts.items()},
            "role": "buyer" if kind == "waste" else "seller", "demo": True,
        })
    # Reason = the factor where this company is the BEST of all candidates (strongest weighted one); else its
    # strongest factor. So "closest" is only said of the closest company.
    best = {f: max(r["parts"][f] for r in out) for f in ("distance", "price", "capacity", "rating")}
    for r in out:
        wins = [f for f in best if r["parts"][f] >= best[f] - 1e-9]
        factor = max(wins or r["parts"], key=lambda f: r["parts"][f])
        key = {"price": "price_buy" if kind == "waste" else "price_sell"}.get(factor, factor)
        r["reason_key"], r["reason_en"] = f"reco_reason_{key}", REASONS[key].format(mat=material, kg=round(kg))
    out.sort(key=lambda r: (-r["score"], r["distance_km"], r["company_id"]))
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out[:top]
