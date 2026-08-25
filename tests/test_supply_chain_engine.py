from decimal import Decimal

from backend.database.models import CompanyPlan, CompanyState, ProductionPlan, PurchaseOrder, SalesPlan, MarketState
from backend.database.init_db import load_initial_companies, load_initial_market
from backend.engine.default_agent import build_default_plans
from backend.engine.product_catalog import initialize_company_state
from backend.engine.supply_chain_engine import run_supply_chain_day, validate_company_plan


def build_market() -> MarketState:
    return MarketState(
        day=1,
        chip_demand=Decimal("240"),
        chip_demand_trend=Decimal("0"),
        chip_spot_price=Decimal("30"),
        chip_contract_price=Decimal("28"),
        wafer_demand=Decimal("100"),
        wafer_spot_price=Decimal("21"),
        equipment_lead_time=2,
        equipment_price_index=Decimal("1"),
        usd_cny_rate=Decimal("7.2"),
        policy_support_level=Decimal("0.5"),
        tech_restriction_level=Decimal("0.2"),
        geopolitical_tension=Decimal("0.2"),
    )


def build_company(company_id: str, cash: str = "10000") -> CompanyState:
    company = CompanyState(
        company_id=company_id,
        name=company_id,
        tier="midstream" if company_id.startswith("MID") else "downstream" if company_id.startswith("DOWN") else "upstream",
        strategy="conservative",
        currency="CNY",
        cash=Decimal(cash),
        debt=Decimal("0"),
        capacity=Decimal("100"),
        capacity_utilization=Decimal("0"),
        inventory=Decimal("0"),
        production_cost=Decimal("1"),
        yield_rate=Decimal("1"),
        tech_level=6,
    )
    initialize_company_state(company)
    company.fixed_cost_daily = Decimal("0")
    return company


def test_production_consumes_inputs_and_completes_after_production_cycle():
    company = build_company("MID_A")
    company.input_inventory = {"wafer": Decimal("10"), "specialty_gas": Decimal("3")}
    plan = CompanyPlan(
        company_id="MID_A",
        day=2,
        production_plan=[ProductionPlan(product_id="chip_28nm", quantity=20)],
    )

    validation = validate_company_plan(company, plan, build_market())
    assert validation.valid is True

    run_supply_chain_day([company], build_market(), [plan], 2)
    assert company.input_inventory["wafer"] == Decimal("9.9950")
    assert company.finished_inventory["chip_28nm"] == Decimal("0")
    assert company.production_queue[0].completion_day == 4

    run_supply_chain_day([company], build_market(), [CompanyPlan(company_id="MID_A", day=4)], 4)
    assert company.finished_inventory["chip_28nm"] == Decimal("20.00")


def test_external_market_consumes_downstream_product_and_pays_revenue():
    company = build_company("DOWN_A")
    company.finished_inventory = {"packaged_chip": Decimal("20")}
    company.inventory = Decimal("20")
    plan = CompanyPlan(
        company_id="DOWN_A",
        day=2,
        sales_plan=[SalesPlan(product_id="packaged_chip", segment="external", quantity=10, unit_price=Decimal("40"))],
    )

    result = run_supply_chain_day([company], build_market(), [plan], 2)

    assert result.transactions[0].buyer_id == "EXTERNAL_MARKET"
    assert result.revenue_day["DOWN_A"] == Decimal("400.00")
    assert company.finished_inventory["packaged_chip"] == Decimal("10.00")


def test_purchase_is_shipped_first_and_paid_when_it_arrives():
    seller = build_company("UPSTREAM_A")
    seller.finished_inventory = {"wafer": Decimal("20")}
    seller.inventory = Decimal("20")
    buyer = build_company("MID_A")
    buyer.input_inventory = {"wafer": Decimal("0"), "specialty_gas": Decimal("3")}
    market = build_market()
    plans = [
        CompanyPlan(
            company_id="UPSTREAM_A",
            day=2,
            sales_plan=[SalesPlan(product_id="wafer", segment="internal", quantity=10, unit_price=Decimal("20"))],
        ),
        CompanyPlan(
            company_id="MID_A",
            day=2,
            purchase_orders=[PurchaseOrder(supplier_id="UPSTREAM_A", product_id="wafer", quantity=10, max_price=Decimal("21"))],
        ),
    ]

    first = run_supply_chain_day([seller, buyer], market, plans, 2)
    assert first.transactions == []
    assert seller.finished_inventory["wafer"] == Decimal("10.00")
    assert buyer.input_inventory["wafer"] == Decimal("0")

    second = run_supply_chain_day([seller, buyer], market, [CompanyPlan(company_id="UPSTREAM_A"), CompanyPlan(company_id="MID_A")], 3)
    assert second.transactions[0].product_type == "wafer"
    assert buyer.input_inventory["wafer"] == Decimal("10.00")
    assert seller.cash == Decimal("10200.00")
    assert buyer.cash == Decimal("9800.00")


def test_three_unpaid_days_bankrupt_a_company():
    company = build_company("MID_A", cash="1")
    company.fixed_cost_daily = Decimal("2")
    empty_plans = [CompanyPlan(company_id="MID_A")]

    run_supply_chain_day([company], build_market(), empty_plans, 2)
    run_supply_chain_day([company], build_market(), empty_plans, 3)
    run_supply_chain_day([company], build_market(), empty_plans, 4)

    assert company.status == "bankrupt"
    assert company.bankruptcy_reason


def test_demo_baseline_runs_thirty_days_without_collapsing_the_market():
    companies = [initialize_company_state(company, "MID_A") for company in load_initial_companies()]
    market = load_initial_market()
    transaction_days = 0
    external_sales = Decimal("0")

    for day in range(2, 32):
        market.day = day
        plans = build_default_plans(companies, market, day)
        result = run_supply_chain_day(companies, market, plans, day)
        transaction_days += bool(result.transactions)
        external_sales += result.sales_quantity_by_product.get("packaged_chip", Decimal("0"))

    assert transaction_days >= 10
    assert external_sales > 0
    assert market.product_prices["chip_28nm"] > 0
    assert not all(company.status == "bankrupt" for company in companies)
