from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response

from backend.api.websocket import manager
from backend.database.init_db import create_game_instance
from backend.database.models import CreateGameResponse, GameState, InterveneRequest, ResumeGameResponse, SaveGameRequest, SaveGameResponse, SaveSlotListResponse, TrendHistoryResponse
from backend.game_service import delete_save, get_game_state, get_latest_game_id, get_trend_history, list_saves, load_game, save_game, step_game
from backend.utils import to_jsonable

router = APIRouter()


@router.post("/game/new", response_model=CreateGameResponse)
def create_game() -> CreateGameResponse:
    game_id = create_game_instance()
    state = get_game_state(game_id)
    return CreateGameResponse(game_id=game_id, current_day=state.current_day)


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
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Game not found") from exc
    await manager.broadcast(game_id, {"type": "day_end", **to_jsonable(state.model_dump())})
    return state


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
