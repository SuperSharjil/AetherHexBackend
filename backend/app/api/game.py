"""Aether Hex — Game API routes."""

import random

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.services.engine.constants import ActionType
from app.services.engine.engine import GameEngine
from app.services.engine.state import GameState
from app.services.game_repository import GameRepository

router = APIRouter()

# Singleton engine instance (in-memory game store)
_game_engine = GameEngine()


class ActionRequest(BaseModel):
    action_type: str
    data: dict


class PauseRespondRequest(BaseModel):
    accept: bool


class EmojiRequest(BaseModel):
    emoji: str


# =============================================================================
# Matchmaking
# =============================================================================

@router.post("/queue")
def join_queue(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Enter the matchmaking queue for a ranked game."""
    # Check if player is already in an active game
    existing = GameRepository.get_active_game_for_player(db, current_user.id)
    if existing:
        raise HTTPException(
            status_code=400,
            detail="You are already in an active game",
        )

    # Check if already in queue
    pos_db = GameRepository.get_queue_position(db, current_user.id)
    pos_engine = _game_engine.get_queue_position(current_user.id)

    if pos_db is None and pos_engine is None:
        # Add to both queues
        _game_engine.enqueue_player(current_user.id, current_user.elo_rating)
        GameRepository.enqueue_player(db, current_user.id, current_user.elo_rating)

        # Try to pair
        paired = GameRepository.try_pair(db)
        if paired:
            red_id, blue_id = paired
            seed = random.randint(100000, 999999)
            game_state = _game_engine.create_game(red_id, blue_id, seed)

            # Persist game
            GameRepository.create_game(db, game_state, red_id, blue_id, seed)

            return {
                "status": "matched",
                "game_id": game_state.game_id,
                "seed": seed,
            }

        pos = _game_engine.get_queue_position(current_user.id)
        return {"status": "queued", "queue_position": pos}
    else:
        pos = pos_db or pos_engine
        return {"status": "queued", "queue_position": pos}


@router.post("/queue/cancel")
def cancel_queue(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Leave the matchmaking queue."""
    _game_engine.cancel_queue(current_user.id)
    GameRepository.cancel_queue(db, current_user.id)
    return {"status": "cancelled"}


# =============================================================================
# Game State
# =============================================================================

@router.get("/active")
def get_active_game(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the active game for the current user."""
    # Check in-memory first
    game_state = _game_engine.get_active_game_for_player(current_user.id)
    if game_state:
        # Determine player color
        player = _game_engine._get_player_color(game_state, current_user.id)
        if player:
            return game_state.get_visible_state(player)

    # Check database
    game = GameRepository.get_active_game_for_player(db, current_user.id)
    if game and game.current_state:
        gs = GameState.from_dict(game.current_state)
        player = _game_engine._get_player_color(gs, current_user.id)
        if player:
            return gs.get_visible_state(player)

    raise HTTPException(status_code=404, detail="No active game found")


@router.get("/{game_id}")
def get_game(
    game_id: str,
    current_user: User = Depends(get_current_user),
):
    """Get vision-filtered game state."""
    game_state = _game_engine.get_game(game_id)
    if game_state is None:
        raise HTTPException(status_code=404, detail="Game not found")

    player = _game_engine._get_player_color(game_state, current_user.id)
    if player is None:
        raise HTTPException(status_code=403, detail="You are not a participant in this game")

    return game_state.get_visible_state(player)


# =============================================================================
# Game Actions
# =============================================================================

@router.post("/{game_id}/action")
def submit_action(
    game_id: str,
    action_req: ActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Submit a game action (move, build, produce, sacrifice, emoji)."""
    try:
        action_type = ActionType(action_req.action_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid action type: {action_req.action_type}")

    accepted, error, state_update = _game_engine.submit_action(
        game_id, current_user.id, action_type, action_req.data,
    )

    if not accepted:
        raise HTTPException(status_code=400, detail=error)

    # Persist the action
    game_state = _game_engine.get_game(game_id)
    if game_state:
        GameRepository.save_action(
            db, game_id, current_user.id,
            action_req.action_type, action_req.data, game_state.turn,
        )
        # Persist updated game state
        if action_type in (ActionType.END_TURN, ActionType.SURRENDER):
            GameRepository.update_game_state(db, game_id, game_state)

    return {
        "accepted": True,
        "state": state_update,
    }


@router.post("/{game_id}/undo")
def undo_action(
    game_id: str,
    current_user: User = Depends(get_current_user),
):
    """Undo the last pending action."""
    accepted, error, state_update = _game_engine.undo_action(game_id, current_user.id)

    if not accepted:
        raise HTTPException(status_code=400, detail=error)

    return {
        "accepted": True,
        "state": state_update,
    }


@router.post("/{game_id}/end-turn")
def end_turn(
    game_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """End the current turn, resolve combat, advance to opponent."""
    accepted, error, state_update = _game_engine.submit_action(
        game_id, current_user.id, ActionType.END_TURN, {},
    )

    if not accepted:
        raise HTTPException(status_code=400, detail=error)

    # Persist
    game_state = _game_engine.get_game(game_id)
    if game_state:
        GameRepository.update_game_state(db, game_id, game_state)

    return {
        "accepted": True,
        "state": state_update,
    }


@router.post("/{game_id}/surrender")
def surrender(
    game_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Forfeit the game."""
    accepted, error, state_update = _game_engine.submit_action(
        game_id, current_user.id, ActionType.SURRENDER, {},
    )

    if not accepted:
        raise HTTPException(status_code=400, detail=error)

    game_state = _game_engine.get_game(game_id)
    if game_state:
        GameRepository.update_game_state(db, game_id, game_state)

    return {
        "accepted": True,
        "status": "surrendered",
        "state": state_update,
    }


@router.get("/{game_id}/history")
def get_history(
    game_id: str,
    since_turn: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get action history for a game."""
    game = GameRepository.get_game(db, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if current_user.id not in (game.red_player_id, game.blue_player_id):
        raise HTTPException(
            status_code=403,
            detail="You are not a participant in this game",
        )

    actions = GameRepository.get_actions(db, game_id, since_turn)
    return {
        "game_id": game_id,
        "actions": [
            {
                "id": a.id,
                "action_type": a.action_type,
                "player_id": a.player_id,
                "data": a.action_data,
                "turn": a.turn_number,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in actions
        ],
    }


# =============================================================================
# Pause & Emoji
# =============================================================================

@router.post("/{game_id}/pause")
def request_pause(
    game_id: str,
    current_user: User = Depends(get_current_user),
):
    """Request a pause."""
    return {
        "accepted": True,
        "message": "Pause request sent to opponent",
    }


@router.post("/{game_id}/pause/respond")
def respond_pause(
    game_id: str,
    req: PauseRespondRequest,
    current_user: User = Depends(get_current_user),
):
    """Accept or refuse a pause."""
    if req.accept:
        return {"status": "paused", "duration_minutes": 10}
    else:
        return {"status": "pause_refused"}


@router.post("/{game_id}/emoji")
def send_emoji(
    game_id: str,
    req: EmojiRequest,
    current_user: User = Depends(get_current_user),
):
    """Send an emoji reaction."""
    accepted, error, state_update = _game_engine.submit_action(
        game_id, current_user.id, ActionType.EMOJI,
        {"emoji": req.emoji},
    )
    if not accepted:
        raise HTTPException(status_code=400, detail=error)
    return {"accepted": True, "emoji": req.emoji}
