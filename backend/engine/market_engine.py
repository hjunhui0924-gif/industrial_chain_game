from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from backend.database.models import AgentIntent, CompanyState, MarketState, TransactionRecord
from backend.utils import average, clamp, quantize_money, quantize_ratio


class MarketEngineResult:
    def __init__(self, transactions: list[TransactionRecord], revenue_day: dict[str, Decimal], profit_day: dict[str, Decimal]):
        self.transactions = transactions
        self.revenue_day = revenue_day
        self.profit_day = profit_day


def run_market_settlement(companies: list[CompanyState], intents: list[AgentIntent], market: MarketState) -> MarketEngineResult:
    intents_by_company = {intent.company_id: intent for intent in intents}
    sellers = []
    buyers = []
    for company in companies:
        intent = intents_by_company[company.company_id]
        offer_quantity = max(Decimal("0"), min(intent.sell_quantity, company.inventory + intent.production_volume))
        if company.tier in {"upstream", "midstream"}:
            sellers.append((company, intent, offer_quantity))
        if company.tier in {"midstream", "downstream"}:
            demand = max(Decimal("0"), company.order_backlog + company.capacity * Decimal("0.35") - company.inventory)
            buyers.append((company, intent, demand))

    sellers.sort(key=lambda item: item[1].sell_price)
    buyers.sort(key=lambda item: item[1].sell_price, reverse=True)

    total_supply = sum(quantity for _, _, quantity in sellers)
    total_demand = sum(quantity for _, _, quantity in buyers)
    premium_factor = _calculate_premium(total_demand, total_supply)
    spot_price = market.chip_spot_price * (Decimal("1") + premium_factor)

    transactions: list[TransactionRecord] = []
    revenue_day: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    profit_day: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))

    buyer_remaining = {company.company_id: demand for company, _, demand in buyers}
    seller_remaining = {company.company_id: quantity for company, _, quantity in sellers}

    for seller, seller_intent, _ in sellers:
        for buyer, _, _ in buyers:
            remaining_supply = seller_remaining[seller.company_id]
            remaining_demand = buyer_remaining[buyer.company_id]
            if remaining_supply <= 0 or remaining_demand <= 0 or seller.company_id == buyer.company_id:
                continue
            quantity = min(remaining_supply, remaining_demand)
            relation_weight = seller.customer_relations.get(buyer.company_id, Decimal("0.5"))
            quantity *= Decimal("0.6") + relation_weight * Decimal("0.4")
            quantity = quantize_money(min(quantity, remaining_supply, remaining_demand))
            if quantity <= 0:
                continue
            transaction_price = quantize_money(max(seller_intent.sell_price, spot_price))
            total_value = quantize_money(transaction_price * quantity)
            transactions.append(
                TransactionRecord(
                    seller_id=seller.company_id,
                    buyer_id=buyer.company_id,
                    product_type="chip",
                    quantity=quantity,
                    unit_price=transaction_price,
                    currency="CNY",
                    total_value=total_value,
                )
            )
            seller_remaining[seller.company_id] = quantize_money(remaining_supply - quantity)
            buyer_remaining[buyer.company_id] = quantize_money(remaining_demand - quantity)
            revenue_day[seller.company_id] += total_value
            profit_day[seller.company_id] += quantize_money(total_value - seller.production_cost * quantity)
            buyer.order_backlog = quantize_money(max(Decimal("0"), buyer.order_backlog - quantity))
            buyer.inventory = quantize_money(buyer.inventory + quantity)
            buyer.cash = quantize_money(buyer.cash - total_value)
            seller.customer_relations[buyer.company_id] = quantize_ratio(clamp(relation_weight + Decimal("0.02"), Decimal("0"), Decimal("1")))

    for company in companies:
        intent = intents_by_company[company.company_id]
        production_volume = quantize_money(min(intent.production_volume, company.capacity))
        company.capacity_utilization = quantize_ratio(clamp(intent.capacity_utilization_target, Decimal("0"), Decimal("1")))
        company.inventory = quantize_money(max(Decimal("0"), company.inventory + production_volume - _sold_quantity(transactions, company.company_id)))
        production_expense = quantize_money(company.production_cost * production_volume)
        company.cash = quantize_money(company.cash + revenue_day[company.company_id] - production_expense)
        profit_day[company.company_id] -= production_expense
        company.profit_ttm = quantize_money(company.profit_ttm * Decimal("0.92") + profit_day[company.company_id])
        company.revenue_ttm = quantize_money(company.revenue_ttm * Decimal("0.92") + revenue_day[company.company_id])
        company.market_share = quantize_ratio(clamp((revenue_day[company.company_id] / max(sum(revenue_day.values(), Decimal("1")), Decimal("1"))), Decimal("0"), Decimal("1")))
        company.customer_satisfaction = quantize_ratio(clamp(company.customer_satisfaction + (Decimal("0.01") if revenue_day[company.company_id] > 0 else Decimal("-0.01")), Decimal("0"), Decimal("1")))

    market.chip_spot_price = quantize_money(max(Decimal("1"), spot_price))
    market.chip_demand = quantize_money(max(Decimal("100"), market.chip_demand + average(buyer_remaining.values(), Decimal("0")) * Decimal("0.03")))
    return MarketEngineResult(transactions, dict(revenue_day), dict(profit_day))


def _calculate_premium(demand: Decimal, supply: Decimal) -> Decimal:
    if supply <= 0:
        return Decimal("0.3")
    if demand > supply:
        return quantize_ratio(Decimal("0.3") * (demand / supply - Decimal("1")))
    if demand <= 0:
        return Decimal("-0.3")
    oversupply = Decimal("-0.2") * (supply / demand - Decimal("1"))
    return max(Decimal("-0.3"), quantize_ratio(oversupply))


def _sold_quantity(transactions: list[TransactionRecord], seller_id: str) -> Decimal:
    return sum((txn.quantity for txn in transactions if txn.seller_id == seller_id), Decimal("0"))
