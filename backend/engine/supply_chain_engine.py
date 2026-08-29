from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from backend.config import BASE_LOAN_RATE_DAILY
from backend.database.models import (
    CapexProject,
    CompanyPlan,
    CompanyState,
    LedgerEntry,
    ProductionBatch,
    RdProject,
    Shipment,
    SupplyOrder,
    TransactionRecord,
)
from backend.engine.product_catalog import daily_cash_burn, get_product, initialize_company_state, product_price
from backend.utils import clamp, quantize_money, quantize_quantity, quantize_ratio


@dataclass
class PlanValidation:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    forecast: dict[str, Decimal | str] = field(default_factory=dict)


@dataclass
class SupplyChainResult:
    day: int = 0
    transactions: list[TransactionRecord] = field(default_factory=list)
    revenue_day: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))
    expense_day: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))
    profit_day: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))
    sales_quantity_by_company: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))
    sales_quantity_by_product: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))
    demand_by_product: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))
    supply_by_product: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))
    warnings: list[str] = field(default_factory=list)
    unpaid_by_company: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))
    production_started_by_company: dict[str, dict[str, Decimal]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(lambda: Decimal("0"))))
    production_completed_by_company: dict[str, dict[str, Decimal]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(lambda: Decimal("0"))))
    input_arrivals_by_company: dict[str, dict[str, Decimal]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(lambda: Decimal("0"))))
    input_consumed_by_company: dict[str, dict[str, Decimal]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(lambda: Decimal("0"))))
    contract_delivered_by_company: dict[str, dict[str, Decimal]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(lambda: Decimal("0"))))
    contract_breaches_by_company: dict[str, dict[str, Decimal]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(lambda: Decimal("0"))))
    contract_penalty_by_company: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: Decimal("0")))


def validate_company_plan(company: CompanyState, plan: CompanyPlan, market) -> PlanValidation:
    initialize_company_state(company)
    errors: list[str] = []
    warnings: list[str] = []
    if company.status == "bankrupt":
        errors.append("企业已经破产，不能提交经营计划。")
    if plan.company_id and plan.company_id != company.company_id:
        errors.append("经营计划所属企业与当前企业不一致。")
    if plan.day and plan.day != market.day + 1 and plan.day != market.day:
        errors.append("经营计划日期不是当前市场日或下一市场日。")
    primary_product_id = company.primary_product_id
    production_cost = max(company.production_cost, Decimal("0.01"))
    requested_production = Decimal("0")
    input_limited_quantity: Decimal | None = None
    for item in plan.production_plan:
        quantity = quantize_money(item.quantity)
        if quantity < 0:
            errors.append(f"生产计划 {item.product_id} 不能为负数。")
            continue
        if item.product_id != primary_product_id:
            errors.append(f"{company.name} 当前只能生产主产品 {primary_product_id}。")
            continue
        spec = get_product(item.product_id)
        requested_production += quantity
        for input_product, ratio in spec.recipe.items():
            available = company.input_inventory.get(input_product, Decimal("0"))
            possible = available / ratio if ratio > 0 else quantity
            input_limited_quantity = possible if input_limited_quantity is None else min(input_limited_quantity, possible)
    if requested_production > company.capacity:
        errors.append(f"生产计划超过当前产能 {company.capacity}。")
    if input_limited_quantity is not None and requested_production > input_limited_quantity:
        errors.append("生产计划需要的投入品库存不足。")

    for order in plan.purchase_orders:
        if order.quantity < 0 or order.max_price < 0:
            errors.append("采购数量和最高采购价不能为负数。")
        if not order.normalized_product_id:
            errors.append("采购订单缺少产品。")
        else:
            try:
                get_product(order.normalized_product_id)
            except KeyError as exc:
                errors.append(str(exc))

    for sale in plan.sales_plan:
        if sale.quantity < 0 or sale.unit_price < 0:
            errors.append("销售数量和报价不能为负数。")
        if sale.product_id != primary_product_id:
            errors.append(f"{company.name} 不能销售非主产品 {sale.product_id}。")
        available = company.finished_inventory.get(sale.product_id, company.inventory)
        if sale.quantity > available:
            warnings.append(f"销售计划超过当前 {sale.product_id} 库存，将按可售库存执行。")

    requested_budget = max(
        Decimal("0"),
        plan.rd_budget,
    ) + max(Decimal("0"), plan.capex_budget) + max(Decimal("0"), plan.marketing_spend) + max(Decimal("0"), plan.loan_repay)
    estimated_production_cost = quantize_money(requested_production * production_cost)
    required_cash = requested_budget + company.fixed_cost_daily + estimated_production_cost
    available_after_plan = company.cash + max(Decimal("0"), plan.loan_request) - required_cash
    if available_after_plan < plan.cash_reserve_target:
        warnings.append("按当前计划结算后，现金可能低于安全线。")
    if plan.rd_budget > 0:
        warnings.append("研发预算会在项目完成前持续占用现金，短期不一定增加收入。")
    if plan.capex_budget > 0:
        warnings.append("扩产预算不会当天增加产能，需等待建设周期。")

    forecast_inventory = company.inventory + requested_production
    forecast_runway = max(Decimal("0"), available_after_plan) / daily_cash_burn(company)
    return PlanValidation(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        forecast={
            "requested_production": quantize_money(requested_production),
            "forecast_inventory": quantize_money(forecast_inventory),
            "cash_after_plan": quantize_money(available_after_plan),
            "cash_runway_days": quantize_money(forecast_runway),
        },
    )


def run_supply_chain_day(
    companies: list[CompanyState],
    market,
    plans: list[CompanyPlan],
    day: int,
) -> SupplyChainResult:
    for company in companies:
        initialize_company_state(company)
    plans_by_company = {plan.company_id: plan for plan in plans}
    result = SupplyChainResult(day=day)
    company_map = {company.company_id: company for company in companies}

    _complete_production(companies, day, result)
    _settle_arrivals(companies, company_map, day, result)
    _mark_overdue_orders(companies, day, result)
    _settle_contracts(companies, company_map, day, result)

    for company in companies:
        plan = plans_by_company.get(company.company_id, CompanyPlan(company_id=company.company_id, day=day))
        validation = validate_company_plan(company, plan, market)
        result.warnings.extend(f"{company.name}：{message}" for message in validation.errors + validation.warnings)
        if validation.errors:
            continue
        _schedule_production(company, plan, day, result)

    _match_internal_purchases(companies, company_map, plans_by_company, market, day, result)
    _sell_to_external_market(companies, plans_by_company, market, day, result)

    for company in companies:
        plan = plans_by_company.get(company.company_id, CompanyPlan(company_id=company.company_id, day=day))
        _apply_finance_and_departments(company, plan, day, result)

    _update_market_prices(market, result)
    _update_company_metrics(companies, result)
    for company in companies:
        result.profit_day[company.company_id] = quantize_money(
            result.revenue_day[company.company_id] - result.expense_day[company.company_id]
        )
    return result


def _complete_production(companies: list[CompanyState], day: int, result: SupplyChainResult) -> None:
    for company in companies:
        remaining_batches: list[ProductionBatch] = []
        for batch in company.production_queue:
            if batch.completion_day > day:
                remaining_batches.append(batch)
                continue
            actual_quantity = quantize_money(batch.planned_quantity * batch.yield_rate)
            company.finished_inventory[batch.product_id] = quantize_money(
                company.finished_inventory.get(batch.product_id, Decimal("0")) + actual_quantity
            )
            result.production_completed_by_company[company.company_id][batch.product_id] += actual_quantity
        company.production_queue = remaining_batches
        _sync_legacy_inventory(company)


def _settle_arrivals(
    companies: list[CompanyState],
    company_map: dict[str, CompanyState],
    day: int,
    result: SupplyChainResult,
) -> None:
    for buyer in companies:
        remaining_shipments: list[Shipment] = []
        for shipment in buyer.inbound_shipments:
            if shipment.arrive_day > day:
                remaining_shipments.append(shipment)
                continue
            seller = company_map.get(shipment.seller_id)
            order = next((item for item in buyer.active_orders if item.order_id == shipment.order_id), None)
            total_value = quantize_money(shipment.quantity * shipment.unit_price)
            if seller is None or buyer.status == "bankrupt" or buyer.cash < total_value:
                if seller is not None:
                    _add_finished_inventory(seller, shipment.product_id, shipment.quantity)
                result.unpaid_by_company[buyer.company_id] += total_value
                if order is not None:
                    order.status = "failed"
                result.warnings.append(f"{buyer.name} 无法支付 {shipment.product_id} 到货款项，订单失败。")
                continue

            buyer.cash = quantize_money(buyer.cash - total_value)
            seller.cash = quantize_money(seller.cash + total_value)
            _record_ledger(seller, day, "销售收入", total_value, f"交付 {shipment.product_id} 给 {buyer.name}")
            _record_ledger(buyer, day, "采购支出", -total_value, f"收到 {shipment.product_id}，支付给 {seller.name}")
            buyer.input_inventory[shipment.product_id] = quantize_money(
                buyer.input_inventory.get(shipment.product_id, Decimal("0")) + shipment.quantity
            )
            result.input_arrivals_by_company[buyer.company_id][shipment.product_id] += shipment.quantity
            result.revenue_day[seller.company_id] += total_value
            result.expense_day[buyer.company_id] += total_value
            result.transactions.append(
                TransactionRecord(
                    seller_id=seller.company_id,
                    buyer_id=buyer.company_id,
                    product_type=shipment.product_id,
                    quantity=shipment.quantity,
                    unit_price=shipment.unit_price,
                    currency="CNY",
                    total_value=total_value,
                    transaction_type="contract" if order and order.due_day > order.placed_day + 1 else "spot",
                    status="completed",
                )
            )
            result.sales_quantity_by_company[seller.company_id] += shipment.quantity
            result.sales_quantity_by_product[shipment.product_id] += shipment.quantity
            if order is not None:
                order.delivered_quantity = quantize_money(order.delivered_quantity + shipment.quantity)
                order.status = "completed" if order.delivered_quantity >= order.quantity else "partial"
                buyer.order_backlog = quantize_money(max(Decimal("0"), buyer.order_backlog - shipment.quantity))
            seller.customer_relations[buyer.company_id] = quantize_ratio(
                clamp(seller.customer_relations.get(buyer.company_id, Decimal("0.5")) + Decimal("0.02"), Decimal("0"), Decimal("1"))
            )
        buyer.inbound_shipments = remaining_shipments
        _sync_legacy_inventory(buyer)


def _mark_overdue_orders(companies: list[CompanyState], day: int, result: SupplyChainResult) -> None:
    for company in companies:
        for order in company.active_orders:
            if order.status not in {"open", "partial"}:
                continue
            if order.due_day < day and order.delivered_quantity < order.quantity:
                order.status = "overdue"
                shortage = quantize_money(order.quantity - order.delivered_quantity)
                company.order_backlog = quantize_money(company.order_backlog + shortage)
                result.warnings.append(f"{company.name} 的 {order.product_id} 订单逾期 {shortage}。")


def _settle_contracts(
    companies: list[CompanyState],
    company_map: dict[str, CompanyState],
    day: int,
    result: SupplyChainResult,
) -> None:
    """Deliver accepted player contracts before ordinary spot sales."""
    for seller in companies:
        if seller.status == "bankrupt":
            continue
        for contract in seller.contracts:
            if contract.status not in {"active", "partial"}:
                continue
            if day < contract.delivery_start_day:
                continue
            remaining = quantize_money(max(Decimal("0"), contract.quantity - contract.delivered_quantity))
            if remaining <= 0:
                contract.status = "completed"
                continue
            available = quantize_money(seller.finished_inventory.get(contract.product_id, Decimal("0")))
            deliverable = quantize_money(min(remaining, available))
            buyer = company_map.get(contract.buyer_id)
            if contract.buyer_id != "EXTERNAL_MARKET" and buyer is None:
                result.warnings.append(f"{seller.name} 的合同 {contract.contract_id} 买方已退出市场。")
                deliverable = Decimal("0")
            unit_price = quantize_money(contract.unit_price)
            total_value = quantize_money(deliverable * unit_price)
            if deliverable > 0 and contract.buyer_id != "EXTERNAL_MARKET" and buyer is not None and buyer.cash < total_value:
                result.unpaid_by_company[buyer.company_id] += total_value
                result.warnings.append(f"{buyer.name} 无法支付合同 {contract.contract_id} 的到货款项。"); deliverable = Decimal("0"); total_value = Decimal("0")
            if deliverable > 0:
                seller.finished_inventory[contract.product_id] = quantize_money(available - deliverable)
                seller.cash = quantize_money(seller.cash + total_value)
                _record_ledger(seller, day, "合同销售收入", total_value, f"履约 {contract.contract_id} {deliverable}")
                result.revenue_day[seller.company_id] += total_value
                result.sales_quantity_by_company[seller.company_id] += deliverable
                result.sales_quantity_by_product[contract.product_id] += deliverable
                result.contract_delivered_by_company[seller.company_id][contract.contract_id] += deliverable
                if buyer is not None:
                    buyer.cash = quantize_money(buyer.cash - total_value)
                    buyer.input_inventory[contract.product_id] = quantize_money(buyer.input_inventory.get(contract.product_id, Decimal("0")) + deliverable)
                    _record_ledger(buyer, day, "合同采购支出", -total_value, f"履约 {contract.contract_id}，支付给 {seller.name}")
                    result.expense_day[buyer.company_id] += total_value
                    result.sales_quantity_by_product[contract.product_id] += Decimal("0")
                    if buyer.order_backlog > 0:
                        buyer.order_backlog = quantize_money(max(Decimal("0"), buyer.order_backlog - deliverable))
                contract.delivered_quantity = quantize_money(contract.delivered_quantity + deliverable)
                result.transactions.append(
                    TransactionRecord(
                        seller_id=seller.company_id,
                        buyer_id=contract.buyer_id,
                        product_type=contract.product_id,
                        quantity=deliverable,
                        unit_price=unit_price,
                        currency="CNY",
                        total_value=total_value,
                        transaction_type="contract",
                        status="completed",
                    )
                )
                seller.customer_relations[contract.buyer_id] = quantize_ratio(
                    clamp(seller.customer_relations.get(contract.buyer_id, Decimal("0.5")) + Decimal("0.01"), Decimal("0"), Decimal("1"))
                )
            if contract.delivered_quantity >= contract.quantity:
                contract.status = "completed"
            elif day >= contract.due_day:
                minimum_quantity = quantize_money(contract.quantity * contract.minimum_delivery_ratio)
                shortage = quantize_money(max(Decimal("0"), minimum_quantity - contract.delivered_quantity))
                contract.status = "breached" if shortage > 0 else "completed"
                if contract.status == "completed":
                    if contract.delivered_quantity < contract.quantity:
                        result.warnings.append(f"{seller.name} 的合同 {contract.contract_id} 达到最低交付量，剩余数量不再追责。")
                    continue
                penalty = quantize_money(shortage * unit_price * contract.penalty_rate)
                contract.breach_penalty = penalty
                result.contract_breaches_by_company[seller.company_id][contract.contract_id] = shortage
                result.contract_penalty_by_company[seller.company_id] += penalty
                _charge(seller, penalty, "合同违约金", result)
                if contract.buyer_id != "EXTERNAL_MARKET":
                    seller.customer_relations[contract.buyer_id] = quantize_ratio(
                        clamp(seller.customer_relations.get(contract.buyer_id, Decimal("0.5")) - Decimal("0.12"), Decimal("0"), Decimal("1"))
                    )
                result.warnings.append(f"{seller.name} 的合同 {contract.contract_id} 违约，缺口 {shortage}，违约金 {penalty}。")
            elif contract.delivered_quantity > 0:
                contract.status = "partial"
        _sync_legacy_inventory(seller)


def _schedule_production(company: CompanyState, plan: CompanyPlan, day: int, result: SupplyChainResult) -> None:
    for index, item in enumerate(plan.production_plan):
        requested = quantize_money(max(Decimal("0"), item.quantity))
        if requested <= 0:
            continue
        spec = get_product(item.product_id)
        quantity = min(requested, company.capacity)
        for input_product, ratio in spec.recipe.items():
            available = company.input_inventory.get(input_product, Decimal("0"))
            quantity = min(quantity, available / ratio)
        cash_available = max(Decimal("0"), company.cash - plan.cash_reserve_target)
        quantity = min(quantity, cash_available / max(company.production_cost, Decimal("0.01")))
        quantity = quantize_money(max(Decimal("0"), quantity))
        if quantity < requested:
            result.warnings.append(f"{company.name} 的生产计划被资源约束缩减为 {quantity}。")
        if quantity <= 0:
            continue
        for input_product, ratio in spec.recipe.items():
            company.input_inventory[input_product] = quantize_quantity(
                company.input_inventory.get(input_product, Decimal("0")) - quantity * ratio
            )
            result.input_consumed_by_company[company.company_id][input_product] += quantize_quantity(quantity * ratio)
        expense = quantize_money(company.production_cost * quantity)
        company.cash = quantize_money(company.cash - expense)
        _record_ledger(company, day, "生产成本", -expense, f"生产 {item.product_id} {quantity}")
        result.expense_day[company.company_id] += expense
        company.production_queue.append(
            ProductionBatch(
                batch_id=f"BATCH-{day}-{company.company_id}-{index}",
                product_id=item.product_id,
                planned_quantity=quantity,
                completion_day=day + spec.production_days,
                yield_rate=company.yield_rate,
            )
        )
        result.production_started_by_company[company.company_id][item.product_id] += quantity
        company.capacity_utilization = quantize_ratio(clamp(quantity / max(company.capacity, Decimal("1")), Decimal("0"), Decimal("1")))


def _match_internal_purchases(
    companies: list[CompanyState],
    company_map: dict[str, CompanyState],
    plans_by_company: dict[str, CompanyPlan],
    market,
    day: int,
    result: SupplyChainResult,
) -> None:
    offers: dict[str, list[dict[str, object]]] = defaultdict(list)
    for seller in companies:
        plan = plans_by_company.get(seller.company_id)
        if plan is None or seller.status == "bankrupt":
            continue
        for sale in plan.sales_plan:
            if sale.segment == "external" or sale.quantity <= 0:
                continue
            available = seller.finished_inventory.get(sale.product_id, Decimal("0"))
            quantity = min(quantize_money(sale.quantity), available)
            if quantity <= 0:
                continue
            offers[sale.product_id].append({"seller": seller, "quantity": quantity, "price": sale.unit_price or product_price(market, sale.product_id)})
            result.supply_by_product[sale.product_id] += quantity

    for buyer in companies:
        plan = plans_by_company.get(buyer.company_id)
        if plan is None or buyer.status == "bankrupt":
            continue
        for index, purchase in enumerate(plan.purchase_orders):
            product_id = purchase.normalized_product_id
            if not product_id or purchase.quantity <= 0:
                continue
            try:
                spec = get_product(product_id)
            except KeyError:
                continue
            requested = quantize_money(purchase.quantity)
            result.demand_by_product[product_id] += requested
            order_id = f"ORDER-{day}-{buyer.company_id}-{index}-{product_id}"
            order = SupplyOrder(
                order_id=order_id,
                supplier_id=purchase.supplier_id,
                product_id=product_id,
                quantity=requested,
                unit_price=purchase.max_price or product_price(market, product_id),
                placed_day=day,
                due_day=day + spec.lead_time_days,
            )
            remaining = requested
            matching_offers = sorted(offers.get(product_id, []), key=lambda item: item["price"])
            for offer in matching_offers:
                seller = offer["seller"]
                if not isinstance(seller, CompanyState) or seller.company_id == buyer.company_id or seller.status == "bankrupt":
                    continue
                if purchase.supplier_id and purchase.supplier_id != seller.company_id:
                    continue
                offer_price = offer["price"]
                if not isinstance(offer_price, Decimal):
                    offer_price = Decimal(str(offer_price))
                if purchase.max_price > 0 and offer_price > purchase.max_price:
                    continue
                available = offer["quantity"]
                if not isinstance(available, Decimal):
                    available = Decimal(str(available))
                quantity = quantize_money(min(remaining, available))
                if quantity <= 0:
                    continue
                seller.finished_inventory[product_id] = quantize_money(seller.finished_inventory.get(product_id, Decimal("0")) - quantity)
                offer["quantity"] = quantize_money(available - quantity)
                buyer.inbound_shipments.append(
                    Shipment(
                        shipment_id=f"SHIP-{order_id}-{seller.company_id}",
                        order_id=order_id,
                        seller_id=seller.company_id,
                        buyer_id=buyer.company_id,
                        product_id=product_id,
                        quantity=quantity,
                        unit_price=offer_price,
                        ship_day=day,
                        arrive_day=day + spec.lead_time_days,
                    )
                )
                remaining = quantize_money(remaining - quantity)
                if remaining <= 0:
                    break
            if remaining > 0:
                buyer.order_backlog = quantize_money(buyer.order_backlog + remaining)
                order.status = "partial" if order.quantity > remaining else "overdue"
                result.warnings.append(f"{buyer.name} 的 {product_id} 采购缺口为 {remaining}。")
            buyer.active_orders.append(order)
        _sync_legacy_inventory(buyer)


def _sell_to_external_market(companies: list[CompanyState], plans_by_company: dict[str, CompanyPlan], market, day: int, result: SupplyChainResult) -> None:
    for product_id, demand in list(market.external_demand.items()):
        if demand <= 0:
            continue
        offers: list[tuple[CompanyState, Decimal, Decimal]] = []
        for seller in companies:
            plan = plans_by_company.get(seller.company_id)
            if plan is None or seller.status == "bankrupt":
                continue
            for sale in plan.sales_plan:
                if sale.product_id != product_id or sale.segment != "external" or sale.quantity <= 0:
                    continue
                available = seller.finished_inventory.get(product_id, Decimal("0"))
                quantity = min(quantize_money(sale.quantity), available)
                if quantity > 0:
                    offers.append((seller, quantity, sale.unit_price or product_price(market, product_id)))
        reference_price = product_price(market, product_id)
        remaining_demand = quantize_money(demand)
        total_supply = sum((item[1] for item in offers), Decimal("0"))
        result.demand_by_product[product_id] += demand
        result.supply_by_product[product_id] += total_supply
        for seller, quantity, ask_price in sorted(offers, key=lambda item: item[2]):
            if remaining_demand <= 0 or ask_price > reference_price * Decimal("1.2"):
                continue
            sold = quantize_money(min(quantity, remaining_demand))
            if sold <= 0:
                continue
            transaction_price = quantize_money(ask_price)
            total_value = quantize_money(sold * transaction_price)
            seller.finished_inventory[product_id] = quantize_money(seller.finished_inventory.get(product_id, Decimal("0")) - sold)
            seller.cash = quantize_money(seller.cash + total_value)
            _record_ledger(seller, day, "终端销售收入", total_value, f"向外部市场销售 {product_id} {sold}")
            result.revenue_day[seller.company_id] += total_value
            result.sales_quantity_by_company[seller.company_id] += sold
            result.sales_quantity_by_product[product_id] += sold
            result.transactions.append(
                TransactionRecord(
                    seller_id=seller.company_id,
                    buyer_id="EXTERNAL_MARKET",
                    product_type=product_id,
                    quantity=sold,
                    unit_price=transaction_price,
                    currency="CNY",
                    total_value=total_value,
                    transaction_type="external",
                    status="completed",
                )
            )
            remaining_demand = quantize_money(remaining_demand - sold)
        market.external_demand[product_id] = quantize_money(max(Decimal("1"), demand + remaining_demand * Decimal("0.02")))
        for seller in companies:
            _sync_legacy_inventory(seller)


def _apply_finance_and_departments(company: CompanyState, plan: CompanyPlan, day: int, result: SupplyChainResult) -> None:
    if company.status == "bankrupt":
        return
    if plan.loan_request > 0:
        max_loan = quantize_money(max(Decimal("0"), company.cash * Decimal("3") * company.credit_rating))
        approved = quantize_money(min(plan.loan_request, max_loan))
        company.cash = quantize_money(company.cash + approved)
        company.debt = quantize_money(company.debt + approved)
        if approved > 0:
            _record_ledger(company, day, "贷款到账", approved, "新增经营贷款")
    if plan.loan_repay > 0:
        repay = quantize_money(min(plan.loan_repay, company.cash, company.debt))
        company.cash = quantize_money(company.cash - repay)
        company.debt = quantize_money(company.debt - repay)
        if repay > 0:
            _record_ledger(company, day, "偿还贷款", -repay, "偿还本金")

    _apply_rd_budget(company, plan.rd_budget, day, result)
    _apply_capex_budget(company, plan.capex_budget, day, result)
    _charge(company, max(Decimal("0"), plan.marketing_spend), "市场部门", result)
    _charge(company, max(Decimal("0"), company.fixed_cost_daily), "固定成本", result)
    interest = quantize_money(company.debt * BASE_LOAN_RATE_DAILY * (Decimal("2") - company.credit_rating))
    _charge(company, interest, "利息", result)

    company.profit_ttm = quantize_money(company.profit_ttm * Decimal("0.92") + result.revenue_day[company.company_id] - result.expense_day[company.company_id])
    company.revenue_ttm = quantize_money(company.revenue_ttm * Decimal("0.92") + result.revenue_day[company.company_id])
    company.cash_runway = quantize_money(company.cash / daily_cash_burn(company))
    company.last_plan_summary = plan.reasoning
    unpaid = result.unpaid_by_company[company.company_id]
    if unpaid > 0 or company.cash_runway < Decimal("5"):
        company.distress_days += 1
        company.status = "distressed"
    else:
        company.distress_days = 0
        company.status = "running"
    if company.distress_days >= 3 and unpaid > 0:
        company.status = "bankrupt"
        company.bankruptcy_reason = "连续三天无法支付到期经营义务。"


def _apply_rd_budget(company: CompanyState, budget: Decimal, day: int, result: SupplyChainResult) -> None:
    if budget <= 0:
        return
    spend = _charge(company, budget, "研发部门", result)
    active = next((project for project in company.rd_projects if project.status == "active"), None)
    if active is None:
        active = RdProject(
            project_id=f"RD-{company.company_id}-{day}",
            product_id=company.primary_product_id,
            target_budget=max(Decimal("50000"), budget * Decimal("5")),
            started_day=day,
            expected_completion_day=day + 5,
        )
        company.rd_projects.append(active)
    active.spent_budget = quantize_money(active.spent_budget + spend)
    active.progress = quantize_ratio(clamp(active.spent_budget / active.target_budget, Decimal("0"), Decimal("1")))
    if active.progress >= 1 and day >= active.expected_completion_day:
        active.status = "completed"
        company.tech_level = min(10, company.tech_level + 1)
        company.production_cost = quantize_money(company.production_cost * Decimal("0.92"))
        company.yield_rate = quantize_ratio(clamp(company.yield_rate + Decimal("0.02"), Decimal("0"), Decimal("1")))
        company.brand_reputation = quantize_ratio(clamp(company.brand_reputation + Decimal("0.02"), Decimal("0"), Decimal("1")))


def _apply_capex_budget(company: CompanyState, budget: Decimal, day: int, result: SupplyChainResult) -> None:
    if budget <= 0:
        return
    spend = _charge(company, budget, "扩产部门", result)
    active = next((project for project in company.capex_projects if project.status == "active"), None)
    if active is None:
        active = CapexProject(
            project_id=f"CAPEX-{company.company_id}-{day}",
            product_id=company.primary_product_id,
            target_budget=max(Decimal("100000"), budget * Decimal("5")),
            capacity_increase=max(Decimal("1"), budget / Decimal("10000")),
            started_day=day,
            expected_completion_day=day + 5,
        )
        company.capex_projects.append(active)
    active.spent_budget = quantize_money(active.spent_budget + spend)
    active.progress = quantize_ratio(clamp(active.spent_budget / active.target_budget, Decimal("0"), Decimal("1")))
    if active.progress >= 1 and day >= active.expected_completion_day:
        active.status = "completed"
        company.capacity = quantize_money(company.capacity + active.capacity_increase)


def _charge(company: CompanyState, amount: Decimal, category: str, result: SupplyChainResult) -> Decimal:
    amount = quantize_money(max(Decimal("0"), amount))
    paid = min(company.cash, amount)
    company.cash = quantize_money(company.cash - paid)
    if paid > 0:
        _record_ledger(company, result.day, category, -paid, category)
    result.expense_day[company.company_id] += amount
    if paid < amount:
        result.unpaid_by_company[company.company_id] += quantize_money(amount - paid)
        result.warnings.append(f"{company.name} 无法完全支付{category}，未支付 {quantize_money(amount - paid)}。")
    return paid


def _update_market_prices(market, result: SupplyChainResult) -> None:
    for product_id, demand in result.demand_by_product.items():
        supply = result.supply_by_product[product_id]
        if supply <= 0 or demand <= 0:
            continue
        ratio = demand / supply
        target_factor = clamp(Decimal("1") + Decimal("0.25") * (ratio - Decimal("1")), Decimal("0.65"), Decimal("1.35"))
        target_price = get_product(product_id).base_price * target_factor
        current_price = product_price(market, product_id)
        # Move toward the supply-demand target instead of compounding the
        # previous day's shock indefinitely.
        market.product_prices[product_id] = quantize_money(current_price * Decimal("0.8") + target_price * Decimal("0.2"))
    market.chip_spot_price = market.product_prices.get("chip_28nm", market.chip_spot_price)
    market.chip_demand = market.external_demand.get("packaged_chip", market.chip_demand)


def _update_company_metrics(companies: list[CompanyState], result: SupplyChainResult) -> None:
    total_by_product: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for company in companies:
        total_by_product[company.primary_product_id] += result.sales_quantity_by_company[company.company_id]
    for company in companies:
        _sync_legacy_inventory(company)
        sold = result.sales_quantity_by_company[company.company_id]
        total = total_by_product[company.primary_product_id]
        if total > 0:
            company.market_share = quantize_ratio(clamp(sold / total, Decimal("0"), Decimal("1")))
        company.customer_satisfaction = quantize_ratio(
            clamp(company.customer_satisfaction + (Decimal("0.01") if sold > 0 else Decimal("-0.005")), Decimal("0"), Decimal("1"))
        )


def _record_ledger(company: CompanyState, day: int, category: str, amount: Decimal, description: str) -> None:
    company.finance_ledger.append(
        LedgerEntry(
            day=day,
            category=category,
            amount=quantize_money(amount),
            cash_after=company.cash,
            description=description,
        )
    )
    if len(company.finance_ledger) > 120:
        company.finance_ledger = company.finance_ledger[-120:]


def _add_finished_inventory(company: CompanyState, product_id: str, quantity: Decimal) -> None:
    company.finished_inventory[product_id] = quantize_money(company.finished_inventory.get(product_id, Decimal("0")) + quantity)
    _sync_legacy_inventory(company)


def _sync_legacy_inventory(company: CompanyState) -> None:
    company.inventory = quantize_money(sum(company.finished_inventory.values(), Decimal("0")))
    company.raw_material_stock = quantize_money(sum(company.input_inventory.values(), Decimal("0")))
