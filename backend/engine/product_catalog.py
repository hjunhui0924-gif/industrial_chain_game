from __future__ import annotations

from decimal import Decimal

from backend.database.models import CompanyState, MarketState, ProductSpec
from backend.utils import quantize_money


# Demo only: keep the catalog small and explicit. Quantities are real display
# units in a new game; the market snapshot can override prices.
PRODUCT_CATALOG: dict[str, ProductSpec] = {
    "wafer": ProductSpec(
        product_id="wafer",
        name="硅片",
        stage="upstream",
        quantity_unit="片",
        base_price=Decimal("2100"),
        production_days=1,
        lead_time_days=1,
        recipe={"raw_silicon": Decimal("1")},
    ),
    "specialty_gas": ProductSpec(
        product_id="specialty_gas",
        name="特种气体",
        stage="upstream",
        quantity_unit="千克",
        base_price=Decimal("800"),
        production_days=1,
        lead_time_days=1,
        recipe={"raw_chemicals": Decimal("1")},
    ),
    "equipment": ProductSpec(
        product_id="equipment",
        name="制造设备",
        stage="upstream",
        quantity_unit="台",
        base_price=Decimal("20000000"),
        production_days=3,
        lead_time_days=2,
        recipe={"steel": Decimal("1")},
    ),
    "chip_28nm": ProductSpec(
        product_id="chip_28nm",
        name="成熟制程芯片",
        stage="midstream",
        quantity_unit="颗",
        base_price=Decimal("30"),
        production_days=2,
        lead_time_days=1,
        recipe={"wafer": Decimal("0.00025"), "specialty_gas": Decimal("0.00005")},
    ),
    "packaged_chip": ProductSpec(
        product_id="packaged_chip",
        name="封装芯片",
        stage="downstream",
        quantity_unit="颗",
        base_price=Decimal("44"),
        production_days=1,
        lead_time_days=1,
        recipe={"chip_28nm": Decimal("1"), "package_material": Decimal("0.1")},
    ),
}

COMPANY_PRIMARY_PRODUCTS = {
    "UPSTREAM_A": "wafer",
    "UPSTREAM_B": "equipment",
    "UPSTREAM_C": "specialty_gas",
    "MID_A": "chip_28nm",
    "MID_B": "chip_28nm",
    "MID_C": "chip_28nm",
    "DOWN_A": "packaged_chip",
    "DOWN_B": "packaged_chip",
    "DOWN_C": "packaged_chip",
}

COMPANY_INITIAL_INPUTS = {
    "UPSTREAM_A": {"raw_silicon": Decimal("5000")},
    "UPSTREAM_B": {"steel": Decimal("5000")},
    "UPSTREAM_C": {"raw_chemicals": Decimal("5000")},
    "MID_A": {"wafer": Decimal("30"), "specialty_gas": Decimal("8")},
    "MID_B": {"wafer": Decimal("24"), "specialty_gas": Decimal("7")},
    "MID_C": {"wafer": Decimal("20"), "specialty_gas": Decimal("6")},
    "DOWN_A": {"chip_28nm": Decimal("26"), "package_material": Decimal("500")},
    "DOWN_B": {"chip_28nm": Decimal("18"), "package_material": Decimal("500")},
    "DOWN_C": {"chip_28nm": Decimal("24"), "package_material": Decimal("500")},
}


def get_product(product_id: str) -> ProductSpec:
    try:
        return PRODUCT_CATALOG[product_id]
    except KeyError as exc:
        raise KeyError(f"Unknown product: {product_id}") from exc


def product_price(market: MarketState, product_id: str) -> Decimal:
    spec = get_product(product_id)
    return market.product_prices.get(product_id, spec.base_price)


def initialize_company_state(company: CompanyState, player_company_id: str | None = None) -> CompanyState:
    """Add demo supply-chain state while preserving the original seed fields."""
    was_initialized = bool(company.primary_product_id)
    primary_product_id = COMPANY_PRIMARY_PRODUCTS.get(company.company_id, "chip_28nm")
    if player_company_id is not None:
        company.player_controlled = company.company_id == player_company_id
    company.primary_product_id = company.primary_product_id or primary_product_id
    company.input_inventory = company.input_inventory or dict(COMPANY_INITIAL_INPUTS.get(company.company_id, {}))
    if not company.finished_inventory:
        company.finished_inventory = {company.primary_product_id: company.inventory}
    else:
        company.inventory = sum(company.finished_inventory.values(), Decimal("0"))
    if not was_initialized and company.fixed_cost_daily <= 0:
        company.fixed_cost_daily = (company.production_cost * company.capacity * Decimal("0.02")).quantize(Decimal("0.01"))
    if not was_initialized and not company.cash_runway:
        company.cash_runway = company.cash / max(company.fixed_cost_daily, Decimal("1"))
    return company


def initialize_companies(companies: list[CompanyState], player_company_id: str | None = None) -> list[CompanyState]:
    return [initialize_company_state(company, player_company_id) for company in companies]


def prepare_realistic_seed(companies: list[CompanyState], market: MarketState, player_company_id: str | None = None) -> None:
    """Convert the reference seed from design units to real display quantities.

    Reference JSON stores money in 10-thousand CNY and capacity/inventory in
    10-thousand units. The engine remains unit-agnostic; a new game gets actual
    CNY and pieces/wafer quantities so the UI does not show tiny demo lots.
    """
    money_scale = Decimal("10000")
    quantity_scale = Decimal("10000")
    for company in companies:
        company.cash = quantize_money(company.cash * money_scale)
        company.debt = quantize_money(company.debt * money_scale)
        company.revenue_ttm = quantize_money(company.revenue_ttm * money_scale)
        company.profit_ttm = quantize_money(company.profit_ttm * money_scale)
        company.rd_investment = quantize_money(company.rd_investment * money_scale)
        company.capacity = quantize_money(company.capacity * quantity_scale)
        company.inventory = quantize_money(company.inventory * quantity_scale)
        company.order_backlog = quantize_money(company.order_backlog * quantity_scale)
        company.input_inventory = {}
        company.finished_inventory = {}
    initialize_companies(companies, player_company_id)
    for company in companies:
        spec = get_product(company.primary_product_id)
        company.input_inventory = {
            input_product: quantize_money(company.capacity * ratio * Decimal("10"))
            for input_product, ratio in spec.recipe.items()
        }
        company.finished_inventory = {company.primary_product_id: company.inventory}
        company.raw_material_stock = quantize_money(sum(company.input_inventory.values(), Decimal("0")))
        company.fixed_cost_daily = quantize_money(company.production_cost * company.capacity * Decimal("0.02"))
        company.cash_runway = quantize_money(company.cash / max(company.fixed_cost_daily, Decimal("1")))

    market.product_prices.update(
        {
            "wafer": Decimal("2100"),
            "specialty_gas": Decimal("800"),
            "equipment": Decimal("20000000"),
            "chip_28nm": Decimal("30"),
            "packaged_chip": Decimal("44"),
        }
    )
    market.chip_spot_price = market.product_prices["chip_28nm"]
    market.chip_contract_price = quantize_money(market.chip_spot_price * Decimal("0.94"))
    market.external_demand = {"packaged_chip": Decimal("6000000")}
    market.chip_demand = market.external_demand["packaged_chip"]


def product_payload() -> list[dict[str, object]]:
    return [spec.model_dump() for spec in PRODUCT_CATALOG.values()]
