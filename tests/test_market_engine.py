from decimal import Decimal

from backend.database.models import AgentIntent, CompanyState, MarketState
from backend.engine.market_engine import run_market_settlement


def build_company(company_id: str, tier: str, inventory: str, order_backlog: str, price: str) -> CompanyState:
    return CompanyState(
        company_id=company_id,
        name=company_id,
        tier=tier,
        strategy="conservative",
        currency="CNY",
        cash=Decimal("1000"),
        debt=Decimal("100"),
        capacity=Decimal("100"),
        capacity_utilization=Decimal("0.5"),
        inventory=Decimal(inventory),
        raw_material_stock=Decimal("10"),
        production_cost=Decimal(price),
        yield_rate=Decimal("0.9"),
        tech_level=6,
        order_backlog=Decimal(order_backlog),
    )


def build_intent(company_id: str, day: int, sell_price: str, sell_quantity: str, production_volume: str = "20") -> AgentIntent:
    return AgentIntent(
        company_id=company_id,
        day=day,
        production_volume=Decimal(production_volume),
        capacity_utilization_target=Decimal("0.6"),
        sell_price=Decimal(sell_price),
        sell_quantity=Decimal(sell_quantity),
        rd_spend=Decimal("5"),
        capex_spend=Decimal("2"),
        marketing_spend=Decimal("1"),
        loan_request=Decimal("0"),
        loan_repay=Decimal("0"),
        reasoning="test",
        confidence=Decimal("0.7"),
    )


def build_market() -> MarketState:
    return MarketState(
        day=1,
        chip_demand=Decimal("120"),
        chip_demand_trend=Decimal("0.1"),
        chip_spot_price=Decimal("10"),
        chip_contract_price=Decimal("9.5"),
        wafer_demand=Decimal("80"),
        wafer_spot_price=Decimal("5"),
        equipment_lead_time=10,
        equipment_price_index=Decimal("1"),
        usd_cny_rate=Decimal("7.2"),
        policy_support_level=Decimal("0.5"),
        tech_restriction_level=Decimal("0.2"),
        geopolitical_tension=Decimal("0.3"),
        active_events=[],
    )


def test_market_settlement_creates_transactions_when_supply_meets_demand():
    seller = build_company("MID_A", "midstream", "50", "10", "4")
    buyer = build_company("DOWN_A", "downstream", "5", "30", "6")
    intents = [
        build_intent("MID_A", 1, "11", "40"),
        build_intent("DOWN_A", 1, "12", "0"),
    ]

    result = run_market_settlement([seller, buyer], intents, build_market())

    assert result.transactions
    assert result.revenue_day["MID_A"] > 0
    assert buyer.inventory > Decimal("5")


def test_market_price_falls_under_oversupply():
    seller = build_company("MID_A", "midstream", "80", "5", "4")
    buyer = build_company("DOWN_A", "downstream", "20", "2", "6")
    market = build_market()
    result = run_market_settlement(
        [seller, buyer],
        [build_intent("MID_A", 1, "9", "70"), build_intent("DOWN_A", 1, "8", "0")],
        market,
    )

    assert market.chip_spot_price < Decimal("10")
    assert isinstance(result.transactions, list)
