from __future__ import annotations

from decimal import Decimal

from backend.config import BASE_LOAN_RATE_DAILY, DEMO_INITIAL_CASH_RUNWAY_DAYS
from backend.database.models import CompanyState, CompanyTemplatePreview, Contract, MarketState, ProductSpec
from backend.utils import clamp, quantize_money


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

COMPANY_TEMPLATE_METADATA = {
    "UPSTREAM_A": ("材料保供型", "以稳定供货和现金安全为主，适合学习上游材料经营。"),
    "UPSTREAM_B": ("设备研发型", "设备周期较长，研发和大额订单会带来更高资金占用。"),
    "UPSTREAM_C": ("材料抢单型", "通过价格和交期争取订单，收益弹性和现金风险都更高。"),
    "MID_A": ("成熟制程龙头型", "产能和客户基础较强，适合第一次体验完整产业链。"),
    "MID_B": ("特色工艺稳健型", "订单较稳定，但需要谨慎安排库存和扩产。"),
    "MID_C": ("研发追赶型", "前期研发投入较高，争取用技术优势换取长期溢价。"),
    "DOWN_A": ("封测保供型", "优先保障交付和客户关系，适合稳健经营。"),
    "DOWN_B": ("封测抢量型", "用积极报价争取终端订单，库存和现金波动更明显。"),
    "DOWN_C": ("模组研发型", "面向高附加值需求，研发投入换取更高产品竞争力。"),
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
    company.template_id = company.template_id or company.company_id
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
        company.cash_runway = quantize_money(company.cash / daily_cash_burn(company))
    return company


def initialize_companies(companies: list[CompanyState], player_company_id: str | None = None) -> list[CompanyState]:
    return [initialize_company_state(company, player_company_id) for company in companies]


def daily_cash_burn(company: CompanyState) -> Decimal:
    """Estimate normal no-revenue cash burn for runway and planning feedback.

    Variable production cost is included at the company's current utilization;
    fixed costs and daily interest remain payable even when production is cut.
    This is deliberately a planning metric, not an extra charge in settlement.
    """
    utilization = clamp(company.capacity_utilization, Decimal("0"), Decimal("1"))
    variable_cost = company.production_cost * company.capacity * utilization
    interest = company.debt * BASE_LOAN_RATE_DAILY * (Decimal("2") - company.credit_rating)
    return quantize_money(max(Decimal("1"), variable_cost + company.fixed_cost_daily + interest))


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
        source_cash = company.cash
        source_debt = company.debt
        leverage = source_debt / source_cash if source_cash > 0 else Decimal("0")
        spec = get_product(company.primary_product_id)
        company.input_inventory = {
            input_product: quantize_money(company.capacity * ratio * Decimal("10"))
            for input_product, ratio in spec.recipe.items()
        }
        company.finished_inventory = {company.primary_product_id: company.inventory}
        company.raw_material_stock = quantize_money(sum(company.input_inventory.values(), Decimal("0")))
        company.fixed_cost_daily = quantize_money(company.production_cost * company.capacity * Decimal("0.02"))

        # Preserve each seed company's debt/equity shape while giving it a
        # quarter of normal operating cash. A short fixed-point iteration keeps
        # the interest component consistent after cash and debt are resized.
        company.cash = quantize_money(company.cash)
        for _ in range(4):
            company.cash = quantize_money(daily_cash_burn(company) * DEMO_INITIAL_CASH_RUNWAY_DAYS)
            company.debt = quantize_money(company.cash * leverage)
        company.cash_runway = quantize_money(company.cash / daily_cash_burn(company))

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


def build_contract_offers(companies: list[CompanyState], market: MarketState, day: int, seller: CompanyState | None) -> list[Contract]:
    """Create a small deterministic set of current-day contract opportunities.

    Offers are deliberately derived from the scenario day and template rather
    than random AI text. The offer is an opportunity; it becomes a real
    obligation only after the player accepts it in a submitted plan.
    """
    if seller is None or seller.status == "bankrupt":
        return []
    product_id = seller.primary_product_id
    spec = get_product(product_id)
    buyer_id = _contract_buyer_id(companies, seller, spec.stage)
    if buyer_id is None:
        return []
    buyer = next((company for company in companies if company.company_id == buyer_id), None)
    if buyer is None and buyer_id != "EXTERNAL_MARKET":
        return []
    existing_ids = {contract.contract_id for contract in seller.contracts}
    contract_id = f"CONTRACT-{day}-{seller.company_id}-{product_id}"
    if contract_id in existing_ids:
        return []
    quantity_ratio = Decimal("0.12") if spec.stage == "downstream" else Decimal("0.16")
    quantity = quantize_money(max(Decimal("1"), seller.capacity * quantity_ratio))
    price_factor = Decimal("1.02") if spec.stage == "downstream" else Decimal("0.98")
    unit_price = quantize_money(product_price(market, product_id) * price_factor)
    return [
        Contract(
            contract_id=contract_id,
            seller_id=seller.company_id,
            buyer_id=buyer_id,
            product_id=product_id,
            quantity=quantity,
            unit_price=unit_price,
            offer_day=day,
            delivery_start_day=day + 1,
            due_day=day + max(3, spec.lead_time_days + 2),
            minimum_delivery_ratio=Decimal("0.80"),
            penalty_rate=Decimal("0.08"),
        )
    ]


def _contract_buyer_id(companies: list[CompanyState], seller: CompanyState, stage: str) -> str | None:
    if stage == "downstream":
        return "EXTERNAL_MARKET"
    target_tier = "midstream" if stage == "upstream" else "downstream"
    buyer = next(
        (company for company in companies if company.tier == target_tier and company.company_id != seller.company_id and company.status != "bankrupt"),
        None,
    )
    return buyer.company_id if buyer else None


def template_payload() -> list[CompanyTemplatePreview]:
    """Return player-facing role previews without exposing fixed AI names."""
    from backend.database.init_db import load_initial_companies, load_initial_market

    companies = load_initial_companies()
    market = load_initial_market()
    prepare_realistic_seed(companies, market)
    previews: list[CompanyTemplatePreview] = []
    for company in companies:
        spec = get_product(company.primary_product_id)
        template_name, description = COMPANY_TEMPLATE_METADATA.get(company.company_id, ("产业链企业模板", ""))
        previews.append(
            CompanyTemplatePreview(
                template_id=company.company_id,
                template_name=template_name,
                description=description,
                tier=company.tier,
                strategy=company.strategy,
                primary_product_id=company.primary_product_id,
                primary_product_name=spec.name,
                quantity_unit=spec.quantity_unit,
                capacity=company.capacity,
                capacity_utilization=company.capacity_utilization,
                inventory=company.inventory,
                cash=company.cash,
                debt=company.debt,
                fixed_cost_daily=company.fixed_cost_daily,
                cash_runway=company.cash_runway,
            )
        )
    return previews
