"""
Aether Hex — Game State & Player State (TDD B.14).

Pure Python dataclasses. No FastAPI/SQLAlchemy dependencies.
Handles serialization, vision filtering, and last-known-state snapshots.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from app.services.engine.constants import (
    Player, TileType, GameStatus, ActionType, Hex,
    Resources, GameAction,
    TURN_TIME_LIMIT_SECONDS,
)
from app.services.engine.hexagon import hex_neighbors, hexes_within_range


@dataclass
class PlayerState:
    """Per-player runtime state during a game."""
    player_id: int
    color: Player
    resources: Resources = field(default_factory=Resources.starting)
    pending_actions: list[GameAction] = field(default_factory=list)
    maintenance_paid: bool = True
    sacrifices_used: dict[str, int] = field(default_factory=dict)  # unit_key -> count
    missed_turns: int = 0

    def to_dict(self) -> dict:
        return {
            "player_id": self.player_id,
            "color": self.color.value,
            "resources": self.resources.to_dict(),
            "pending_actions": [a.to_dict() for a in self.pending_actions],
            "maintenance_paid": self.maintenance_paid,
            "missed_turns": self.missed_turns,
        }

    @classmethod
    def from_dict(cls, d: dict) -> PlayerState:
        return cls(
            player_id=d["player_id"],
            color=Player(d["color"]),
            resources=Resources.from_dict(d.get("resources", {})),
            pending_actions=[
                GameAction(
                    action_type=ActionType(a["action_type"]),
                    player=Player(a["player"]),
                    data=a["data"],
                    turn=a.get("turn", 0),
                )
                for a in d.get("pending_actions", [])
            ],
            maintenance_paid=d.get("maintenance_paid", True),
            missed_turns=d.get("missed_turns", 0),
        )


@dataclass
class GameState:
    """
    Complete runtime game state for one active game.

    The hexes dict uses (x, y) tuples as keys.
    Serialization uses "x,y" string keys for JSON compatibility.
    """
    game_id: str
    turn: int
    active_player: Player
    seed: int
    hexes: dict[tuple[int, int], Hex] = field(default_factory=dict)
    players: dict[Player, PlayerState] = field(default_factory=dict)
    events: list[GameAction] = field(default_factory=list)
    status: GameStatus = GameStatus.ACTIVE
    winner: Optional[Player] = None
    paused_until: Optional[datetime] = None
    timer_remaining: int = TURN_TIME_LIMIT_SECONDS
    turn_started_at: Optional[float] = None
    last_known_states: dict[Player, dict[tuple[int, int], dict]] = field(
        default_factory=lambda: {Player.RED: {}, Player.BLUE: {}}
    )

    # --- Hex Access Helpers ---

    def get_hex(self, x: int, y: int) -> Optional[Hex]:
        return self.hexes.get((x, y))

    def set_hex(self, x: int, y: int, hex_tile: Hex):
        self.hexes[(x, y)] = hex_tile

    def get_adjacent_hexes(self, x: int, y: int) -> list[Hex]:
        """Return all adjacent hex objects within map bounds."""
        result = []
        for nx, ny in hex_neighbors(x, y):
            h = self.hexes.get((nx, ny))
            if h:
                result.append(h)
        return result

    def get_contested_hexes(self) -> list[tuple[int, int]]:
        """Return coords of all hexes with units from both players."""
        contested = []
        for coord, hex_tile in self.hexes.items():
            if hex_tile.is_contested:
                contested.append(coord)
        return contested

    def get_player_hexes(self, player: Player) -> list[tuple[int, int]]:
        """Return coords of all hexes owned by a player."""
        return [
            coord for coord, h in self.hexes.items()
            if h.ownership == player
        ]

    def get_townhall(self, player: Player) -> Optional[tuple[int, int]]:
        """Return the coord of a player's townhall."""
        for coord, h in self.hexes.items():
            if h.tile_type == TileType.TOWNHALL and h.ownership == player:
                return coord
        return None

    # --- Vision System (TDD B.7) ---

    def calculate_vision(self, player: Player) -> set[tuple[int, int]]:
        """Return all hex coords in active vision for a player."""
        visible: set[tuple[int, int]] = set()
        for coord, hex_tile in self.hexes.items():
            if hex_tile.ownership != player:
                continue
            # Vision from buildings
            for b in hex_tile.buildings:
                if b is not None:
                    vision_range = b.stats.vision
                    visible.update(hexes_within_range(coord[0], coord[1], vision_range))
            # Vision from units
            for unit in hex_tile.units:
                vision_range = unit.vision
                visible.update(hexes_within_range(coord[0], coord[1], vision_range))
        # Filter to valid coords
        return {c for c in visible if c in self.hexes}

    def get_visible_state(self, player: Player) -> dict:
        """
        Return vision-filtered state dict for a player.
        Hexes outside vision show last-known state or border only.
        """
        visible_coords = self.calculate_vision(player)
        hex_data = {}

        for coord, hex_tile in self.hexes.items():
            if coord in visible_coords:
                hd = hex_tile.to_dict()
                hd["visible"] = True
                hex_data[f"{coord[0]},{coord[1]}"] = hd
            else:
                # Show last known state or just tile border
                last = self.last_known_states.get(player, {}).get(coord)
                if last:
                    hd = dict(last)
                    hd["visible"] = False
                else:
                    # Never seen — show only border (biome hidden)
                    hd = {
                        "x": hex_tile.x,
                        "y": hex_tile.y,
                        "biome": "UNKNOWN",
                        "tile_type": hex_tile.tile_type.value,
                        "ownership": hex_tile.ownership.value,
                        "influence": 0.0,
                        "buildings": [None, None, None],
                        "units": [],
                        "visible": False,
                        "last_known_buildings": None,
                        "last_known_units": None,
                    }
                hex_data[f"{coord[0]},{coord[1]}"] = hd

        player_state = self.players.get(player)
        opponent = Player.BLUE if player == Player.RED else Player.RED
        opp_state = self.players.get(opponent)

        return {
            "game_id": self.game_id,
            "turn": self.turn,
            "active_player": self.active_player.value,
            "player": player_state.to_dict() if player_state else None,
            "opponent_color": opponent.value,
            "hexes": hex_data,
            "timer_remaining": self.timer_remaining,
            "status": self.status.value,
            "winner": self.winner.value if self.winner else None,
        }

    def snapshot_last_known(self, player: Player):
        """Save current visible state as last-known for a player."""
        visible = self.calculate_vision(player)
        snap = {}
        for coord in visible:
            snap[coord] = self.hexes[coord].to_dict()
        self.last_known_states[player] = snap

    # --- Serialization ---

    def to_dict(self) -> dict:
        """Full serialization for persistence (JSONB)."""
        return {
            "game_id": self.game_id,
            "turn": self.turn,
            "active_player": self.active_player.value,
            "seed": self.seed,
            "hexes": {f"{x},{y}": h.to_dict() for (x, y), h in self.hexes.items()},
            "players": {
                color.value: ps.to_dict()
                for color, ps in self.players.items()
            },
            "events": [e.to_dict() for e in self.events],
            "status": self.status.value,
            "winner": self.winner.value if self.winner else None,
            "paused_until": self.paused_until.isoformat() if self.paused_until else None,
            "timer_remaining": self.timer_remaining,
        }

    @classmethod
    def from_dict(cls, d: dict) -> GameState:
        """Deserialize from dict (e.g., after loading from JSONB)."""
        # Rebuild hexes
        hexes = {}
        for key, hd in d.get("hexes", {}).items():
            x, y = map(int, key.split(","))
            hexes[(x, y)] = Hex.from_dict(hd)

        # Rebuild players
        players = {}
        for color_str, pd in d.get("players", {}).items():
            players[Player(color_str)] = PlayerState.from_dict(pd)

        paused = d.get("paused_until")
        if paused:
            paused = datetime.fromisoformat(paused)

        return cls(
            game_id=d["game_id"],
            turn=d.get("turn", 1),
            active_player=Player(d["active_player"]),
            seed=d.get("seed", 0),
            hexes=hexes,
            players=players,
            events=[
                GameAction(
                    action_type=ActionType(e["action_type"]),
                    player=Player(e["player"]),
                    data=e["data"],
                    turn=e.get("turn", 0),
                )
                for e in d.get("events", [])
            ],
            status=GameStatus(d.get("status", "ACTIVE")),
            winner=Player(d["winner"]) if d.get("winner") else None,
            paused_until=paused,
            timer_remaining=d.get("timer_remaining", TURN_TIME_LIMIT_SECONDS),
        )
