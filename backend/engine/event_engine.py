from __future__ import annotations

import random
from decimal import Decimal

from backend.database.models import CompanyState, GameEvent, MarketState
from backend.utils import D, clamp, quantize_money, quantize_ratio


class EventEngineResult:
    def __init__(self, event: dict | None):
        self.event = event


def apply_daily_event(companies: list[CompanyState], market: MarketState, event_pool: list[GameEvent], forced_event_id: str | None = None) -> EventEngineResult:
    event = None
    if forced_event_id:
        event = next((candidate for candidate in event_pool if candidate.event_id == forced_event_id), None)
    else:
        eligible = [candidate for candidate in event_pool if _is_eligible(candidate, market.day)]
        if eligible:
            event = random.choice(eligible)

    if event is None:
        market.active_events = []
        return EventEngineResult(None)

    affected_companies = extract_affected_companies(event)
    apply_event_effects(companies, market, event)
    market.active_events = [event.event_id]
    return EventEngineResult(
        {
            "event_id": event.event_id,
            "event_type": event.category,
            "source": "player_trigger" if forced_event_id else "local_pool",
            "title": event.title,
            "description": event.description,
            "effects": event.effects,
            "duration_days": event.duration_days,
            "affected_companies": affected_companies,
        }
    )


def apply_event_effects(companies: list[CompanyState], market: MarketState, event: GameEvent) -> None:
    company_map = {company.company_id: company for company in companies}
    for key, raw_delta in event.effects.items():
        delta = D(raw_delta)
        if key.startswith("market."):
            attr = key.split(".", 1)[1]
            current_value = getattr(market, attr)
            if isinstance(current_value, int):
                setattr(market, attr, int(current_value + int(delta)))
            else:
                updated = current_value * (Decimal("1") + delta) if abs(delta) < 1 else current_value + delta
                setattr(market, attr, quantize_money(updated) if "price" in attr or attr.endswith("demand") else quantize_ratio(clamp(updated, Decimal("0"), Decimal("1.5"))))
            continue
        company_id, attr = key.split(".", 1)
        company = company_map.get(company_id)
        if company is None:
            continue
        current_value = getattr(company, attr)
        updated = current_value * (Decimal("1") + delta) if abs(delta) < 1 else current_value + delta
        if attr in {"inventory", "cash", "order_backlog", "production_cost"}:
            setattr(company, attr, quantize_money(max(Decimal("0"), updated)))
        elif attr in {"rd_progress", "capacity_utilization", "credit_rating", "market_share", "brand_reputation", "customer_satisfaction"}:
            setattr(company, attr, quantize_ratio(clamp(updated, Decimal("0"), Decimal("1.5"))))
        else:
            setattr(company, attr, updated)


def extract_affected_companies(event: GameEvent) -> list[str]:
    affected_companies: list[str] = []
    for key in event.effects:
        if key.startswith("market."):
            continue
        company_id = key.split(".", 1)[0]
        if company_id not in affected_companies:
            affected_companies.append(company_id)
    return affected_companies


def _is_eligible(event: GameEvent, day: int) -> bool:
    minimum_day = int(event.trigger_conditions.get("market_day_min", 1))
    if day < minimum_day:
        return False
    probability = D(event.probability_base)
    return random.random() <= float(probability)
