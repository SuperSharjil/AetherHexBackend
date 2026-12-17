"""
Aether Hex — Game persistence service.
Handles CRUD for games, actions, history, and matchmaking.
"""

from __future__ import annotations
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.game import Game, GameAction, MoveHistory, MatchmakingEntry
from app.services.engine.state import GameState


class GameRepository:
    """Service for persisting game data to PostgreSQL."""

    @staticmethod
    def create_game(
        db: Session,
        game_state: GameState,
        red_player_id: int,
        blue_player_id: int,
        seed: int,
    ) -> Game:
        """Create a new game record."""
        game = Game(
            id=game_state.game_id,
            red_player_id=red_player_id,
            blue_player_id=blue_player_id,
            seed=seed,
            status=game_state.status.value,
            current_state=game_state.to_dict(),
        )
        db.add(game)
        db.commit()
        db.refresh(game)
        return game

    @staticmethod
    def get_game(db: Session, game_id: str) -> Optional[Game]:
        """Get a game by ID."""
        return db.query(Game).filter(Game.id == game_id).first()

    @staticmethod
    def update_game_state(db: Session, game_id: str, game_state: GameState):
        """Persist the current game state to JSONB."""
        game = db.query(Game).filter(Game.id == game_id).first()
        if game:
            game.current_state = game_state.to_dict()
            game.status = game_state.status.value
            if game_state.winner:
                game.result = f"{game_state.winner.value}_WIN"
                winner_player = game_state.players[game_state.winner]
                game.winner_id = winner_player.player_id
                game.finished_at = datetime.utcnow()
            db.commit()

    @staticmethod
    def save_action(
        db: Session,
        game_id: str,
        player_id: int,
        action_type: str,
        action_data: dict,
        turn_number: int,
    ):
        """Record a single game action."""
        action = GameAction(
            game_id=game_id,
            player_id=player_id,
            action_type=action_type,
            action_data=action_data,
            turn_number=turn_number,
        )
        db.add(action)
        db.commit()

    @staticmethod
    def get_actions(
        db: Session,
        game_id: str,
        since_turn: int | None = None,
    ) -> list[GameAction]:
        """Get action history for a game, optionally since a turn number."""
        query = db.query(GameAction).filter(GameAction.game_id == game_id)
        if since_turn is not None:
            query = query.filter(GameAction.turn_number >= since_turn)
        return query.order_by(GameAction.created_at).all()

    @staticmethod
    def save_move_history(
        db: Session,
        game_id: str,
        turn_number: int,
        player_id: int,
        hex_states: dict,
    ):
        """Save a snapshot of hex states at turn end."""
        record = MoveHistory(
            game_id=game_id,
            turn_number=turn_number,
            player_id=player_id,
            hex_states=hex_states,
        )
        db.add(record)
        db.commit()

    @staticmethod
    def get_active_game_for_player(db: Session, player_id: int) -> Optional[Game]:
        """Find the active game a player is in."""
        return (
            db.query(Game)
            .filter(
                (Game.red_player_id == player_id) | (Game.blue_player_id == player_id),
                Game.status.in_(["ACTIVE", "PAUSED"]),
            )
            .first()
        )

    @staticmethod
    def finish_game(db: Session, game_id: str, result: str, winner_id: int | None):
        """Mark a game as finished."""
        game = db.query(Game).filter(Game.id == game_id).first()
        if game:
            game.status = "FINISHED"
            game.result = result
            game.winner_id = winner_id
            game.finished_at = datetime.utcnow()
            db.commit()

    # --- Matchmaking ---

    @staticmethod
    def enqueue_player(db: Session, player_id: int, elo_rating: int) -> int:
        """Add player to matchmaking queue. Returns queue position."""
        existing = db.query(MatchmakingEntry).filter(
            MatchmakingEntry.player_id == player_id
        ).first()
        if existing:
            return (
                db.query(MatchmakingEntry).count()
            )
        entry = MatchmakingEntry(player_id=player_id, elo_rating=elo_rating)
        db.add(entry)
        db.commit()
        return db.query(MatchmakingEntry).count()

    @staticmethod
    def cancel_queue(db: Session, player_id: int) -> bool:
        """Remove player from matchmaking queue."""
        entry = db.query(MatchmakingEntry).filter(
            MatchmakingEntry.player_id == player_id
        ).first()
        if entry:
            db.delete(entry)
            db.commit()
            return True
        return False

    @staticmethod
    def try_pair(db: Session) -> Optional[tuple[int, int]]:
        """Try to pair first two players in queue (FIFO)."""
        entries = (
            db.query(MatchmakingEntry)
            .order_by(MatchmakingEntry.joined_at)
            .limit(2)
            .all()
        )
        if len(entries) >= 2:
            p1 = entries[0]
            p2 = entries[1]
            db.delete(p1)
            db.delete(p2)
            db.commit()
            import random
            if random.random() < 0.5:
                return (p1.player_id, p2.player_id)
            else:
                return (p2.player_id, p1.player_id)
        return None

    @staticmethod
    def get_queue_position(db: Session, player_id: int) -> Optional[int]:
        """Get player's position in queue (1-indexed)."""
        entries = (
            db.query(MatchmakingEntry)
            .order_by(MatchmakingEntry.joined_at)
            .all()
        )
        for i, entry in enumerate(entries):
            if entry.player_id == player_id:
                return i + 1
        return None
