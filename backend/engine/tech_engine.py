from __future__ import annotations

from decimal import Decimal

from backend.database.models import AgentIntent, CompanyState, MarketState
from backend.utils import clamp, quantize_money, quantize_ratio

UPGRADE_COSTS = {
    1: Decimal("5000"),
    2: Decimal("8000"),
    3: Decimal("12000"),
    4: Decimal("20000"),
    5: Decimal("50000"),
    6: Decimal("150000"),
    7: Decimal("400000"),
    8: Decimal("800000"),
    9: Decimal("2000000"),
}
RD_THRESHOLDS = {
    1: Decimal("3000"),
    2: Decimal("5000"),
    3: Decimal("7000"),
    4: Decimal("12000"),
    5: Decimal("25000"),
    6: Decimal("50000"),
    7: Decimal("120000"),
    8: Decimal("250000"),
    9: Decimal("600000"),
    10: Decimal("1000000"),
}


def apply_tech_progress(companies: list[CompanyState], intents_by_company: dict[str, AgentIntent], market: MarketState) -> None:
    for company in companies:
        intent = intents_by_company[company.company_id]
        threshold = RD_THRESHOLDS.get(company.tech_level, Decimal("1000000"))
        yield_factor = Decimal("0.8") + Decimal("0.4") * company.yield_rate
        policy_bonus = Decimal("1.0") + Decimal("0.5") * market.policy_support_level
        progress_gain = (intent.rd_spend / threshold) * yield_factor * policy_bonus
        progress = company.rd_progress + progress_gain
        if market.tech_restriction_level > Decimal("0.5") and company.tech_level >= 7:
            progress -= Decimal("0.03")
        company.rd_progress = clamp(quantize_ratio(progress), Decimal("0"), Decimal("1.5"))
        company.rd_investment = intent.rd_spend
        company.cash = quantize_money(company.cash - intent.rd_spend - intent.capex_spend)
        if company.rd_progress >= Decimal("1.0") and company.tech_level < 10:
            upgrade_cost = UPGRADE_COSTS[company.tech_level]
            if company.cash > upgrade_cost:
                company.cash = quantize_money(company.cash - upgrade_cost)
                company.tech_level += 1
                company.rd_progress = Decimal("0")
                company.production_cost = quantize_money(company.production_cost * Decimal("0.92"))
                company.brand_reputation = clamp(company.brand_reputation + Decimal("0.02"), Decimal("0"), Decimal("1"))
