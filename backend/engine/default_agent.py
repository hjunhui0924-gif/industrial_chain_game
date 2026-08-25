from __future__ import annotations

from decimal import Decimal

from backend.database.models import AgentIntent, CompanyPlan, CompanyState, ProductionPlan, PurchaseOrder, SalesPlan
from backend.engine.product_catalog import get_product, initialize_company_state, product_price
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


SUPPLIER_BY_PRODUCT = {
    "wafer": "UPSTREAM_A",
    "specialty_gas": "UPSTREAM_C",
    "equipment": "UPSTREAM_B",
    "chip_28nm": "MID_A",
}


def build_default_plans(companies: list[CompanyState], market, day: int) -> list[CompanyPlan]:
    """Generate explainable baseline plans for non-player companies and autopilot demos."""
    for company in companies:
        initialize_company_state(company)
    plans: list[CompanyPlan] = []
    for company in companies:
        if company.status == "bankrupt":
            plans.append(CompanyPlan(company_id=company.company_id, day=day, reasoning="企业已破产，不再提交经营计划。"))
            continue
        product_id = company.primary_product_id
        spec = get_product(product_id)
        inventory = company.finished_inventory.get(product_id, Decimal("0"))
        strategy = company.strategy
        if strategy == "aggressive":
            utilization = Decimal("0.82")
            price_factor = Decimal("0.94")
        elif strategy == "rd_focused":
            utilization = Decimal("0.62")
            price_factor = Decimal("1.06")
        else:
            utilization = Decimal("0.70")
            price_factor = Decimal("1.00")
        if inventory > company.capacity * Decimal("0.8"):
            utilization -= Decimal("0.12")
        if company.order_backlog > company.capacity * Decimal("0.25"):
            utilization += Decimal("0.10")
        utilization = clamp(utilization, Decimal("0.25"), Decimal("0.92"))
        production_quantity = quantize_money(company.capacity * utilization)
        price = quantize_money(product_price(market, product_id) * price_factor)
        sales_quantity = quantize_money(inventory * (Decimal("0.8") if strategy == "conservative" else Decimal("1")))
        if product_id == "packaged_chip":
            external_demand = market.external_demand.get(product_id, Decimal("0"))
            sales_quantity = quantize_money(min(sales_quantity, external_demand / max(Decimal("1"), Decimal("3"))))

        purchases: list[PurchaseOrder] = []
        for input_product, ratio in spec.recipe.items():
            needed = quantize_money(production_quantity * ratio)
            available = company.input_inventory.get(input_product, Decimal("0"))
            inbound = sum(
                (shipment.quantity for shipment in company.inbound_shipments if shipment.product_id == input_product),
                Decimal("0"),
            )
            committed = sum(
                (
                    max(Decimal("0"), order.quantity - order.delivered_quantity)
                    for order in company.active_orders
                    if order.product_id == input_product and order.status in {"open", "partial"}
                ),
                Decimal("0"),
            )
            shortage = quantize_money(max(Decimal("0"), needed - available - inbound - committed))
            supplier_id = SUPPLIER_BY_PRODUCT.get(input_product, "EXTERNAL_SUPPLIER")
            if shortage > 0 and supplier_id != "EXTERNAL_SUPPLIER":
                purchases.append(
                    PurchaseOrder(
                        supplier_id=supplier_id,
                        product=input_product,
                        product_id=input_product,
                        quantity=shortage,
                        max_price=quantize_money(product_price(market, input_product) * Decimal("1.15")),
                    )
                )

        sales_segment = "external" if product_id == "packaged_chip" else "internal"
        plans.append(
            CompanyPlan(
                company_id=company.company_id,
                day=day,
                production_plan=[ProductionPlan(product_id=product_id, quantity=production_quantity)],
                purchase_orders=purchases,
                sales_plan=[SalesPlan(product_id=product_id, segment=sales_segment, quantity=sales_quantity, unit_price=price)],
                rd_budget=quantize_money(company.cash * company.rd_priority * Decimal("0.003")),
                capex_budget=quantize_money(company.cash * company.expansion_drive * Decimal("0.0015")),
                loan_request=quantize_money(company.debt * Decimal("0.05")) if company.cash_runway < Decimal("8") else Decimal("0"),
                loan_repay=quantize_money(min(company.cash * Decimal("0.005"), company.debt * Decimal("0.01"))),
                cash_reserve_target=quantize_money(company.fixed_cost_daily * Decimal("10")),
                reasoning=f"{strategy}策略：依据库存天数、订单和现金跑道调整产量与报价。",
                confidence=Decimal("0.65"),
            )
        )
    return plans
