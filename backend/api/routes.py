from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response

from backend.api.websocket import manager
from backend.database.init_db import create_game_instance
from backend.database.models import AgentDecisionListResponse, CompanyPlan, CompanyTemplateListResponse, CreateGameRequest, CreateGameResponse, FinanceLedgerResponse, GameState, InterveneRequest, PlanValidationResponse, ResumeGameResponse, SaveGameRequest, SaveGameResponse, SaveSlotListResponse, TrendHistoryResponse
from backend.game_service import GameOverError, PlanRequiredError, delete_save, get_agent_decisions, get_game_state, get_latest_game_id, get_player_ledger, get_player_plan_validation, get_trend_history, list_saves, load_game, save_game, step_game, submit_player_plan
from backend.engine.product_catalog import template_payload
from backend.utils import to_jsonable

router = APIRouter()


@router.get("/game/templates", response_model=CompanyTemplateListResponse)
def game_templates() -> CompanyTemplateListResponse:
    return CompanyTemplateListResponse(templates=template_payload())


@router.post("/game/new", response_model=CreateGameResponse)
def create_game(request: CreateGameRequest | None = None) -> CreateGameResponse:
    try:
        game_id = create_game_instance(
            player_company_id=request.player_company_id if request else None,
            player_company_name=request.player_company_name if request else None,
            company_template_id=request.company_template_id if request else None,
            scenario_id=request.scenario_id if request else "quarterly_v1",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    state = get_game_state(game_id)
    return CreateGameResponse(
        game_id=game_id,
        current_day=state.current_day,
        player_company_id=state.player_company_id,
        player_company_name=state.player_company_name,
        company_template_id=state.company_template_id,
        scenario=state.scenario,
    )


@router.get("/game/latest", response_model=ResumeGameResponse)
def get_latest_game() -> ResumeGameResponse:
    return ResumeGameResponse(game_id=get_latest_game_id())


@router.get("/game/{game_id}/state", response_model=GameState)
def game_state(game_id: str) -> GameState:
    try:
        return get_game_state(game_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc


@router.get("/game/{game_id}/history", response_model=TrendHistoryResponse)
def game_history(game_id: str) -> TrendHistoryResponse:
    try:
        history = get_trend_history(game_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc
    return TrendHistoryResponse(**history)


@router.post("/game/{game_id}/step", response_model=GameState)
async def step_once(game_id: str) -> GameState:
    try:
        state = step_game(game_id)
    except PlanRequiredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GameOverError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc
    await manager.broadcast(game_id, {"type": "day_end", **to_jsonable(state.model_dump())})
    return state


@router.post("/game/{game_id}/intervene", response_model=GameState)
async def intervene(game_id: str, request: InterveneRequest) -> GameState:
    if request.action != "trigger_event":
        raise HTTPException(status_code=400, detail="Unsupported action")
    try:
        state = step_game(game_id, forced_event_id=request.event_id)
    except PlanRequiredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GameOverError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc
    await manager.broadcast(game_id, {"type": "day_end", **to_jsonable(state.model_dump())})
    return state


@router.post("/game/{game_id}/plan/validate", response_model=PlanValidationResponse)
def validate_plan(game_id: str, request: CompanyPlan) -> PlanValidationResponse:
    try:
        validation = get_player_plan_validation(game_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc
    return PlanValidationResponse(
        valid=validation.valid,
        errors=validation.errors,
        warnings=validation.warnings,
        forecast=validation.forecast,
    )


@router.post("/game/{game_id}/plan", response_model=PlanValidationResponse)
def submit_plan(game_id: str, request: CompanyPlan) -> PlanValidationResponse:
    try:
        validation = submit_player_plan(game_id, request)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc
    return PlanValidationResponse(
        valid=validation.valid,
        errors=validation.errors,
        warnings=validation.warnings,
        forecast=validation.forecast,
    )


@router.get("/game/{game_id}/decisions", response_model=AgentDecisionListResponse)
def agent_decisions(game_id: str) -> AgentDecisionListResponse:
    try:
        return AgentDecisionListResponse(decisions=get_agent_decisions(game_id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc


@router.get("/game/{game_id}/ledger", response_model=FinanceLedgerResponse)
def player_ledger(game_id: str) -> FinanceLedgerResponse:
    try:
        payload = get_player_ledger(game_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc
    return FinanceLedgerResponse(**payload)


@router.get("/saves", response_model=SaveSlotListResponse)
def get_saves() -> SaveSlotListResponse:
    return SaveSlotListResponse(saves=list_saves())


@router.post("/game/{game_id}/save", response_model=SaveGameResponse)
def save_current_game(game_id: str, request: SaveGameRequest) -> SaveGameResponse:
    try:
        slot = save_game(game_id, request.save_name)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc
    return SaveGameResponse(slot=slot)


@router.post("/saves/{slot_id}/load", response_model=GameState)
async def load_saved_game(slot_id: int) -> GameState:
    try:
        state = load_game(slot_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Save not found") from exc
    await manager.broadcast(state.game_id, {"type": "day_end", **to_jsonable(state.model_dump())})
    return state


@router.delete("/saves/{slot_id}")
def remove_save(slot_id: int) -> Response:
    try:
        delete_save(slot_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Save not found") from exc
    return Response(status_code=204)
