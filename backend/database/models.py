from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field

Tier = Literal["upstream", "midstream", "downstream", "foreign"]
Strategy = Literal["conservative", "aggressive", "rd_focused"]
Currency = Literal["CNY", "USD"]


class ProductSpec(BaseModel):
    product_id: str
    name: str
    stage: str
    quantity_unit: str = "个"
    base_price: Decimal
    production_days: int = 1
    lead_time_days: int = 1
    recipe: dict[str, Decimal] = Field(default_factory=dict)
    quality_requirement: Decimal = Decimal("0")


class PurchaseOrder(BaseModel):
    supplier_id: str
    product: str = ""
    product_id: str = ""
    quantity: Decimal = Decimal("0")
    max_price: Decimal = Decimal("0")

    @property
    def normalized_product_id(self) -> str:
        return self.product_id or self.product


class ProductionPlan(BaseModel):
    product_id: str
    quantity: Decimal = Decimal("0")


class SalesPlan(BaseModel):
    product_id: str
    segment: str = "spot"
    quantity: Decimal = Decimal("0")
    unit_price: Decimal = Decimal("0")


class ContractAction(BaseModel):
    action: Literal["accept", "reject", "cancel"]
    contract_id: str


class Contract(BaseModel):
    contract_id: str
    seller_id: str
    buyer_id: str
    product_id: str
    quantity: Decimal
    unit_price: Decimal
    offer_day: int
    delivery_start_day: int
    due_day: int
    minimum_delivery_ratio: Decimal = Decimal("0.80")
    penalty_rate: Decimal = Decimal("0.08")
    delivered_quantity: Decimal = Decimal("0")
    status: Literal["offered", "active", "completed", "partial", "breached", "rejected", "cancelled"] = "offered"
    accepted_day: int | None = None
    breach_penalty: Decimal = Decimal("0")


class ProductionBatch(BaseModel):
    batch_id: str
    product_id: str
    planned_quantity: Decimal
    completion_day: int
    yield_rate: Decimal


class Shipment(BaseModel):
    shipment_id: str
    order_id: str
    seller_id: str
    buyer_id: str
    product_id: str
    quantity: Decimal
    unit_price: Decimal
    ship_day: int
    arrive_day: int
    status: Literal["in_transit", "completed", "failed"] = "in_transit"


class SupplyOrder(BaseModel):
    order_id: str
    supplier_id: str
    product_id: str
    quantity: Decimal
    unit_price: Decimal
    placed_day: int
    due_day: int
    delivered_quantity: Decimal = Decimal("0")
    status: Literal["open", "partial", "completed", "overdue", "failed"] = "open"


class RdProject(BaseModel):
    project_id: str
    product_id: str
    target_budget: Decimal
    spent_budget: Decimal = Decimal("0")
    progress: Decimal = Decimal("0")
    started_day: int
    expected_completion_day: int
    status: Literal["active", "completed", "failed"] = "active"


class CapexProject(BaseModel):
    project_id: str
    product_id: str
    target_budget: Decimal
    spent_budget: Decimal = Decimal("0")
    progress: Decimal = Decimal("0")
    capacity_increase: Decimal
    started_day: int
    expected_completion_day: int
    status: Literal["active", "completed", "failed"] = "active"


class LedgerEntry(BaseModel):
    day: int
    category: str
    amount: Decimal
    cash_after: Decimal
    description: str = ""


class SettlementCashFlow(BaseModel):
    category: str
    amount: Decimal
    description: str = ""


class SettlementSummary(BaseModel):
    day: int
    opening_cash: Decimal
    closing_cash: Decimal
    cash_change: Decimal
    cash_flow: list[SettlementCashFlow] = Field(default_factory=list)
    opening_finished_inventory: dict[str, Decimal] = Field(default_factory=dict)
    closing_finished_inventory: dict[str, Decimal] = Field(default_factory=dict)
    production_started: dict[str, Decimal] = Field(default_factory=dict)
    production_completed: dict[str, Decimal] = Field(default_factory=dict)
    input_arrivals: dict[str, Decimal] = Field(default_factory=dict)
    input_consumed: dict[str, Decimal] = Field(default_factory=dict)
    sales: dict[str, Decimal] = Field(default_factory=dict)
    contract_delivered: dict[str, Decimal] = Field(default_factory=dict)
    contract_breaches: dict[str, Decimal] = Field(default_factory=dict)
    contract_penalty: Decimal = Decimal("0")
    ai_reactions: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    reconciliation: dict[str, Decimal] = Field(default_factory=dict)


class CompanyPlan(BaseModel):
    company_id: str = ""
    day: int = 0
    production_plan: list[ProductionPlan] = Field(default_factory=list)
    purchase_orders: list[PurchaseOrder] = Field(default_factory=list)
    sales_plan: list[SalesPlan] = Field(default_factory=list)
    contract_actions: list[ContractAction] = Field(default_factory=list)
    rd_budget: Decimal = Decimal("0")
    capex_budget: Decimal = Decimal("0")
    marketing_spend: Decimal = Decimal("0")
    loan_request: Decimal = Decimal("0")
    loan_repay: Decimal = Decimal("0")
    cash_reserve_target: Decimal = Decimal("0")
    reasoning: str = ""
    confidence: Decimal = Decimal("0.5")


class CompanyState(BaseModel):
    company_id: str
    name: str
    tier: Tier
    strategy: Strategy
    currency: Currency
    cash: Decimal
    debt: Decimal
    revenue_ttm: Decimal = Decimal("0")
    profit_ttm: Decimal = Decimal("0")
    credit_rating: Decimal = Decimal("0.5")
    capacity: Decimal
    capacity_utilization: Decimal = Decimal("0")
    inventory: Decimal = Decimal("0")
    raw_material_stock: Decimal = Decimal("0")
    production_cost: Decimal
    yield_rate: Decimal = Decimal("0.8")
    tech_level: int
    rd_investment: Decimal = Decimal("0")
    rd_progress: Decimal = Decimal("0")
    patent_count: int = 0
    market_share: Decimal = Decimal("0")
    brand_reputation: Decimal = Decimal("0.5")
    customer_satisfaction: Decimal = Decimal("0.5")
    order_backlog: Decimal = Decimal("0")
    risk_appetite: Decimal = Decimal("0.5")
    rd_priority: Decimal = Decimal("0.5")
    expansion_drive: Decimal = Decimal("0.5")
    supplier_relations: dict[str, Decimal] = Field(default_factory=dict)
    customer_relations: dict[str, Decimal] = Field(default_factory=dict)
    memory_summary: str = ""
    player_controlled: bool = False
    template_id: str = ""
    primary_product_id: str = ""
    input_inventory: dict[str, Decimal] = Field(default_factory=dict)
    finished_inventory: dict[str, Decimal] = Field(default_factory=dict)
    inbound_shipments: list[Shipment] = Field(default_factory=list)
    production_queue: list[ProductionBatch] = Field(default_factory=list)
    active_orders: list[SupplyOrder] = Field(default_factory=list)
    contracts: list[Contract] = Field(default_factory=list)
    rd_projects: list[RdProject] = Field(default_factory=list)
    capex_projects: list[CapexProject] = Field(default_factory=list)
    finance_ledger: list[LedgerEntry] = Field(default_factory=list)
    fixed_cost_daily: Decimal = Decimal("0")
    cash_runway: Decimal = Decimal("0")
    distress_days: int = 0
    status: Literal["running", "distressed", "bankrupt"] = "running"
    bankruptcy_reason: str = ""
    last_plan_summary: str = ""


class MarketState(BaseModel):
    day: int = 1
    chip_demand: Decimal
    chip_demand_trend: Decimal = Decimal("0")
    chip_spot_price: Decimal
    chip_contract_price: Decimal
    wafer_demand: Decimal
    wafer_spot_price: Decimal
    equipment_lead_time: int
    equipment_price_index: Decimal
    usd_cny_rate: Decimal
    policy_support_level: Decimal
    tech_restriction_level: Decimal
    geopolitical_tension: Decimal
    active_events: list[str] = Field(default_factory=list)
    product_prices: dict[str, Decimal] = Field(default_factory=lambda: {
        "wafer": Decimal("2100"),
        "specialty_gas": Decimal("800"),
        "equipment": Decimal("20000000"),
        "chip_28nm": Decimal("30"),
        "packaged_chip": Decimal("44"),
    })
    external_demand: dict[str, Decimal] = Field(default_factory=lambda: {"packaged_chip": Decimal("6000000")})


class QuarterObjective(BaseModel):
    objective_id: str
    name: str
    description: str = ""
    weight: int = 0
    target: Any = None
    current: Any = None
    progress: Decimal = Decimal("0")
    completed: bool = False
    unit: str = ""


class ScenarioState(BaseModel):
    scenario_id: str = "quarterly_v1"
    name: str = "季度经营：90 天"
    current_day: int = 1
    total_days: int = 90
    remaining_days: int = 90
    status: Literal["running", "completed", "bankrupt"] = "running"
    score: int = 0
    objectives: list[QuarterObjective] = Field(default_factory=list)


class QuarterResult(BaseModel):
    scenario_id: str = "quarterly_v1"
    status: Literal["victory", "completed", "bankrupt"]
    current_day: int
    total_days: int
    score: int = 0
    objectives: list[QuarterObjective] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    key_decisions: list[str] = Field(default_factory=list)
    key_risks: list[str] = Field(default_factory=list)


class CompanyTemplatePreview(BaseModel):
    template_id: str
    template_name: str
    description: str = ""
    tier: Tier
    strategy: Strategy
    primary_product_id: str
    primary_product_name: str
    quantity_unit: str
    capacity: Decimal
    capacity_utilization: Decimal
    inventory: Decimal
    cash: Decimal
    debt: Decimal
    fixed_cost_daily: Decimal
    cash_runway: Decimal


class AgentIntent(BaseModel):
    company_id: str
    day: int
    production_volume: Decimal = Decimal("0")
    capacity_utilization_target: Decimal = Decimal("0")
    purchase_orders: list[PurchaseOrder] = Field(default_factory=list)
    sell_price: Decimal = Decimal("0")
    sell_quantity: Decimal = Decimal("0")
    priority_customers: list[str] = Field(default_factory=list)
    rd_spend: Decimal = Decimal("0")
    capex_spend: Decimal = Decimal("0")
    marketing_spend: Decimal = Decimal("0")
    loan_request: Decimal = Decimal("0")
    loan_repay: Decimal = Decimal("0")
    reasoning: str = ""
    confidence: Decimal = Decimal("0.5")


class TransactionRecord(BaseModel):
    seller_id: str
    buyer_id: str
    product_type: str
    quantity: Decimal
    unit_price: Decimal
    currency: Currency
    total_value: Decimal
    transaction_type: str = "spot"
    status: str = "completed"


class GameEvent(BaseModel):
    event_id: str
    category: str
    title: str
    description: str
    effects: dict[str, Any] = Field(default_factory=dict)
    duration_days: int = 1
    probability_base: Decimal = Decimal("0.05")
    trigger_conditions: dict[str, Any] = Field(default_factory=dict)
    subcategory: str | None = None
    news_template: str | None = None
    affected_companies: list[str] = Field(default_factory=list)


class GameState(BaseModel):
    game_id: str
    current_day: int
    market: MarketState
    companies: list[CompanyState]
    transactions: list[TransactionRecord] = Field(default_factory=list)
    events: list[dict[str, Any]] = Field(default_factory=list)
    daily_report: str = ""
    player_company_id: str | None = None
    player_company_name: str = ""
    company_template_id: str = ""
    scenario: ScenarioState = Field(default_factory=ScenarioState)
    settlement: SettlementSummary | None = None
    quarter_result: QuarterResult | None = None
    contract_offers: list[Contract] = Field(default_factory=list)
    player_plan_status: Literal["not_required", "required", "submitted", "completed", "game_over"] = "not_required"
    pending_plan: CompanyPlan | None = None
    products: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CreateGameResponse(BaseModel):
    game_id: str
    current_day: int
    player_company_id: str | None = None
    player_company_name: str = ""
    company_template_id: str = ""
    scenario: ScenarioState = Field(default_factory=ScenarioState)


class CreateGameRequest(BaseModel):
    player_company_id: str | None = None
    player_company_name: str | None = None
    company_template_id: str | None = None
    scenario_id: str = "quarterly_v1"


class CompanyTemplateListResponse(BaseModel):
    templates: list[CompanyTemplatePreview] = Field(default_factory=list)


class PlanValidationResponse(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    forecast: dict[str, Any] = Field(default_factory=dict)


class InterveneRequest(BaseModel):
    action: str
    event_id: str
    target_company: str | None = None


class AutoPlayRequest(BaseModel):
    enabled: bool
    speed: str = "auto_slow"


class SaveGameRequest(BaseModel):
    save_name: str = "快速存档"


class SaveSlotSummary(BaseModel):
    slot_id: int
    game_id: str
    save_name: str
    saved_at: str
    day: int
    leader_name: str = ""
    chip_price: str = "0"


class SaveGameResponse(BaseModel):
    slot: SaveSlotSummary


class SaveSlotListResponse(BaseModel):
    saves: list[SaveSlotSummary] = Field(default_factory=list)


class TrendHistoryResponse(BaseModel):
    days: list[int] = Field(default_factory=list)
    chip_spot_price: list[float] = Field(default_factory=list)
    chip_demand: list[float] = Field(default_factory=list)
    leader_cash: list[float] = Field(default_factory=list)


class AgentDecisionRecord(BaseModel):
    day: int
    company_id: str
    intent: dict[str, Any]
    reasoning: str
    confidence: Decimal


class AgentDecisionListResponse(BaseModel):
    decisions: list[AgentDecisionRecord] = Field(default_factory=list)


class FinanceLedgerResponse(BaseModel):
    company_id: str
    entries: list[LedgerEntry] = Field(default_factory=list)


class ResumeGameResponse(BaseModel):
    game_id: str | None = None
