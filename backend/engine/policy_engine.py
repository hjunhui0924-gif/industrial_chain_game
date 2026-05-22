from __future__ import annotations

from decimal import Decimal

from backend.config import BASE_LOAN_RATE_DAILY, SUBSIDY_INTERVAL_DAYS
from backend.database.models import AgentIntent, CompanyState, MarketState
from backend.utils import clamp, quantize_money, quantize_ratio


def apply_financing_and_subsidies(companies: list[CompanyState], intents_by_company: dict[str, AgentIntent], market: MarketState, day: int) -> None:
    for company in companies:
        intent = intents_by_company[company.company_id]
        if intent.loan_request > 0:
            max_loan = company.cash * Decimal("3") * company.credit_rating
            approved_loan = min(intent.loan_request, max_loan)
            company.cash = quantize_money(company.cash + approved_loan)
            company.debt = quantize_money(company.debt + approved_loan)
        if intent.loan_repay > 0:
            actual_repay = min(intent.loan_repay, company.cash, company.debt)
            company.cash = quantize_money(company.cash - actual_repay)
            company.debt = quantize_money(company.debt - actual_repay)
        interest = company.debt * BASE_LOAN_RATE_DAILY * (Decimal("2") - company.credit_rating)
        company.cash = quantize_money(company.cash - interest)

        if day % SUBSIDY_INTERVAL_DAYS == 0 and company.tier in {"upstream", "midstream"}:
            rd_ratio = Decimal("0") if company.revenue_ttm <= 0 else company.rd_investment / company.revenue_ttm
            if company.tech_level >= 5 and rd_ratio > Decimal("0.08"):
                subsidy = company.revenue_ttm * Decimal("0.015") * market.policy_support_level
                company.cash = quantize_money(company.cash + subsidy)

        debt_pressure = Decimal("0") if company.cash <= 0 else company.debt / company.cash
        credit_shift = Decimal("0.02") if debt_pressure < Decimal("2") else Decimal("-0.03")
        profit_signal = Decimal("0.02") if company.profit_ttm > 0 else Decimal("-0.02")
        company.credit_rating = quantize_ratio(clamp(company.credit_rating + credit_shift + profit_signal, Decimal("0.1"), Decimal("0.98")))
