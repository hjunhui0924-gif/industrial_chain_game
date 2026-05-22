from __future__ import annotations

from decimal import Decimal

from backend.database.models import AgentIntent, CompanyState
from backend.utils import D, clamp, quantize_money, quantize_ratio


PRICE_MULTIPLIERS = {
    "conservative": Decimal("1.01"),
    "aggressive": Decimal("0.97"),
    "rd_focused": Decimal("1.03"),
}


def build_default_intents(companies: list[CompanyState], day: int, chip_spot_price: Decimal) -> list[AgentIntent]:
    intents: list[AgentIntent] = []
    for company in companies:
        base_utilization = clamp(
            D(company.capacity_utilization) + (D(company.order_backlog) / max(D(company.capacity), Decimal("1"))) * Decimal("0.10"),
            Decimal("0.45"),
            Decimal("0.92"),
        )
        production_volume = quantize_money(company.capacity * base_utilization)
        sell_quantity = quantize_money(min(company.inventory + production_volume, production_volume * Decimal("1.15")))
        strategy_multiplier = PRICE_MULTIPLIERS[company.strategy]
        quality_premium = Decimal("1") + (Decimal(company.tech_level) * Decimal("0.015"))
        sell_price = quantize_money(chip_spot_price * strategy_multiplier * quality_premium)
        rd_spend = quantize_money(company.cash * D(company.rd_priority) * Decimal("0.005"))
        capex_spend = quantize_money(company.cash * D(company.expansion_drive) * Decimal("0.003"))
        loan_request = Decimal("0")
        if company.cash < company.debt * Decimal("0.15"):
            loan_request = quantize_money(company.debt * Decimal("0.08"))
        loan_repay = quantize_money(min(company.cash * Decimal("0.01"), company.debt * Decimal("0.015")))
        intents.append(
            AgentIntent(
                company_id=company.company_id,
                day=day,
                production_volume=production_volume,
                capacity_utilization_target=quantize_ratio(base_utilization),
                sell_price=sell_price,
                sell_quantity=sell_quantity,
                rd_spend=rd_spend,
                capex_spend=capex_spend,
                marketing_spend=quantize_money(company.cash * Decimal("0.0015")),
                loan_request=loan_request,
                loan_repay=loan_repay,
                reasoning=f"根据库存、订单和{company.strategy}策略调整产销与研发。",
                confidence=Decimal("0.68"),
            )
        )
    return intents
