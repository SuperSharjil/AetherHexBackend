"""
Aether Hex — Game Engine Orchestrator.

Ties together map generation, state, rules, and influence into a single
GameEngine class. Maintains an in-memory store of active games.
"""

from __future__ import annotations
import random
import time
import uuid
from typing import Optional

from app.services.engine.constants import (
    Player, BuildingType, UnitType, ActionType, SacrificeType,
    GameStatus, Building, Resources, GameAction, MatchmakingEntry,
    TURN_TIME_LIMIT_SECONDS, STARTING_ELO,
)
from app.services.engine.map_generation import MapGenerator
from app.services.engine.state import GameState, PlayerState
from app.services.engine.rules import (
    validate_move, validate_build, validate_produce, validate_sacrifice,
    resolve_all_combat, check_win_condition, process_turn_start,
    apply_action_cost, refund_action_cost,
)
from app.services.engine.influence import calculate_influence_bfs


class GameEngine:
    """
    Central orchestrator for all game operations.

    Maintains an in-memory store of active games.
    All methods are synchronous — the engine is a pure-Python library.
    """

    def __init__(self):
        self._games: dict[str, GameState] = {}
        self._matchmaking_queue: list[MatchmakingEntry] = []

    # =========================================================================
    # Game Creation & Lifecycle
    # =========================================================================

    def create_game(
        self,
        red_player_id: int,
        blue_player_id: int,
        seed: int | None = None,
    ) -> GameState:
        """
        Create a new game with the given players.

        Args:
            red_player_id: Player assigned to Red (goes first)
            blue_player_id: Player assigned to Blue
            seed: 6-digit seed for map generation (random if None)

        Returns:
            Fully initialized GameState
        """
        if seed is None:
            seed = random.randint(100000, 999999)

        game_id = str(uuid.uuid4())

        # Generate map
        gen = MapGenerator(seed=seed)
        hex_map = gen.generate()

        # Place Townhall buildings
        red_th = hex_map[(0, 12)]
        red_th.buildings[0] = Building(
            building_type=BuildingType.TOWNHALL,
            built_this_turn=False,
        )

        blue_th = hex_map[(0, -12)]
        blue_th.buildings[0] = Building(
            building_type=BuildingType.TOWNHALL,
            built_this_turn=False,
        )

        # Initialize player states
        red_state = PlayerState(
            player_id=red_player_id,
            color=Player.RED,
            resources=Resources.starting(),
        )
        blue_state = PlayerState(
            player_id=blue_player_id,
            color=Player.BLUE,
            resources=Resources.starting(),
        )

        game_state = GameState(
            game_id=game_id,
            turn=1,
            active_player=Player.RED,  # Red always goes first
            seed=seed,
            hexes=hex_map,
            players={Player.RED: red_state, Player.BLUE: blue_state},
            status=GameStatus.ACTIVE,
            timer_remaining=TURN_TIME_LIMIT_SECONDS,
            turn_started_at=time.time(),
        )

        # Initial influence calculation for starting territory
        calculate_influence_bfs(Player.RED, hex_map, maintenance_paid=True)
        calculate_influence_bfs(Player.BLUE, hex_map, maintenance_paid=True)

        self._games[game_id] = game_state
        return game_state

    def get_game(self, game_id: str) -> Optional[GameState]:
        """Retrieve an active game by ID."""
        return self._games.get(game_id)

    def get_active_game_for_player(self, player_id: int) -> Optional[GameState]:
        """Find the active game a player is participating in."""
        for game_state in self._games.values():
            if game_state.status not in (GameStatus.ACTIVE, GameStatus.PAUSED):
                continue
            for player in game_state.players.values():
                if player.player_id == player_id:
                    return game_state
        return None

    # =========================================================================
    # Action Submission
    # =========================================================================

    def submit_action(
        self,
        game_id: str,
        player_id: int,
        action_type: ActionType,
        data: dict,
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """
        Submit a player action for validation and add to pending queue.

        Returns: (accepted, error_message, updated_state_for_client)
        """
        game_state = self._games.get(game_id)
        if game_state is None:
            return False, "Game not found", None

        if game_state.status != GameStatus.ACTIVE:
            return False, f"Game is {game_state.status.value}", None

        # Determine player color
        player = self._get_player_color(game_state, player_id)
        if player is None:
            return False, "You are not a participant in this game", None

        if player != game_state.active_player:
            return False, "It is not your turn", None

        if action_type == ActionType.END_TURN:
            return self._handle_end_turn(game_state, player)

        if action_type == ActionType.SURRENDER:
            return self._handle_surrender(game_state, player)

        # Validate based on action type
        valid, error = self._validate_action(action_type, data, player, game_state)
        if not valid:
            return False, error, None

        # Deduct cost
        action = GameAction(
            action_type=action_type,
            player=player,
            data=data,
            turn=game_state.turn,
        )

        if not apply_action_cost(action, player, game_state):
            return False, "Insufficient resources", None

        # Apply tentative action to game state
        if action_type == ActionType.MOVE:
            self._apply_move(action, player, game_state)
        elif action_type == ActionType.BUILD:
            self._apply_build(action, player, game_state)
        elif action_type == ActionType.PRODUCE:
            self._apply_produce(action, player, game_state)
        elif action_type == ActionType.SACRIFICE:
            self._apply_sacrifice(action, player, game_state)

        # Add to pending actions
        player_state = game_state.players[player]
        player_state.pending_actions.append(action)

        # Return updated state for the client
        visible_state = game_state.get_visible_state(player)
        return True, None, visible_state

    def undo_action(
        self, game_id: str, player_id: int
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """Undo the last pending action for the player."""
        game_state = self._games.get(game_id)
        if game_state is None:
            return False, "Game not found", None

        player = self._get_player_color(game_state, player_id)
        if player is None:
            return False, "Not a participant", None

        player_state = game_state.players[player]
        if not player_state.pending_actions:
            return False, "No actions to undo", None

        last_action = player_state.pending_actions.pop()

        # Refund cost
        refund_action_cost(last_action, player, game_state)

        # Reverse the action's effect on game state
        self._reverse_action(last_action, player, game_state)

        visible_state = game_state.get_visible_state(player)
        return True, None, visible_state

    # =========================================================================
    # Turn Management
    # =========================================================================

    def _handle_end_turn(
        self, game_state: GameState, player: Player
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """End the current player's turn and advance to the opponent."""
        # Resolve combat on all contested hexes
        combat_results = resolve_all_combat(game_state)

        # Check win condition
        winner = check_win_condition(game_state)
        if winner:
            game_state.status = GameStatus.FINISHED
            game_state.winner = winner
            return True, None, game_state.to_dict()

        # Snapshot last known state for outgoing player
        game_state.snapshot_last_known(player)

        # Advance turn
        opponent = Player.BLUE if player == Player.RED else Player.RED
        game_state.active_player = opponent
        game_state.turn += 1
        game_state.timer_remaining = TURN_TIME_LIMIT_SECONDS
        game_state.turn_started_at = time.time()

        # Process start of turn for opponent
        process_turn_start(opponent, game_state)

        # Record combat events
        for result in combat_results:
            game_state.events.append(GameAction(
                action_type=ActionType.COMBAT,
                player=Player.NEUTRAL,
                data=result.to_dict(),
                turn=game_state.turn - 1,
            ))

        # Build state responses for both players
        return True, None, game_state.to_dict()

    def _handle_surrender(
        self, game_state: GameState, player: Player
    ) -> tuple[bool, Optional[str], Optional[dict]]:
        """Handle player surrender."""
        winner = Player.BLUE if player == Player.RED else Player.RED
        game_state.status = GameStatus.FINISHED
        game_state.winner = winner
        return True, None, game_state.to_dict()

    # =========================================================================
    # Action Validation
    # =========================================================================

    def _validate_action(
        self,
        action_type: ActionType,
        data: dict,
        player: Player,
        game_state: GameState,
    ) -> tuple[bool, Optional[str]]:
        """Route action validation to the correct validator."""
        if action_type == ActionType.MOVE:
            from_coord = tuple(data.get("from", (0, 0)))
            to_coord = tuple(data.get("to", (0, 0)))
            unit_type_str = data.get("unit_type")
            if not unit_type_str:
                return False, "unit_type is required for MOVE"
            unit_type = UnitType(unit_type_str)
            # Find the specific unit instance on the source hex
            source_hex = game_state.get_hex(from_coord[0], from_coord[1])
            if source_hex is None:
                return False, "Source hex not found"
            unit = next(
                (u for u in source_hex.units if u.unit_type == unit_type and u.player == player),
                None,
            )
            if unit is None:
                return False, "Unit not found on source hex"
            return validate_move(unit, from_coord, to_coord, game_state)

        elif action_type == ActionType.BUILD:
            building_type_str = data.get("building_type")
            if not building_type_str:
                return False, "building_type is required for BUILD"
            building_type = BuildingType(building_type_str)
            coord = tuple(data.get("coord", (0, 0)))
            return validate_build(building_type, coord, player, game_state)

        elif action_type == ActionType.PRODUCE:
            coord = tuple(data.get("coord", (0, 0)))
            building_type_str = data.get("building_type")
            unit_type_str = data.get("unit_type")
            if not building_type_str or not unit_type_str:
                return False, "building_type and unit_type required for PRODUCE"
            hex_tile = game_state.get_hex(coord[0], coord[1])
            if hex_tile is None:
                return False, "Hex not found"
            building = next(
                (b for b in hex_tile.buildings
                 if b is not None and b.building_type == BuildingType(building_type_str)),
                None,
            )
            if building is None:
                return False, f"No {building_type_str} on this hex"
            return validate_produce(building, UnitType(unit_type_str), coord, player, game_state)

        elif action_type == ActionType.SACRIFICE:
            coord = tuple(data.get("coord", (0, 0)))
            unit_type_str = data.get("unit_type")
            sac_type_str = data.get("sacrifice_type")
            if not unit_type_str or not sac_type_str:
                return False, "unit_type and sacrifice_type required for SACRIFICE"
            hex_tile = game_state.get_hex(coord[0], coord[1])
            if hex_tile is None:
                return False, "Hex not found"
            unit = next(
                (u for u in hex_tile.units
                 if u.unit_type == UnitType(unit_type_str) and u.player == player),
                None,
            )
            if unit is None:
                return False, "Unit not found on this hex"
            return validate_sacrifice(unit, SacrificeType(sac_type_str), coord, player, game_state)

        elif action_type == ActionType.EMOJI:
            # Emojis are always valid (just a fixed set, handled by frontend)
            return True, None

        else:
            return False, f"Unknown action type: {action_type.value}"

    # =========================================================================
    # Apply Actions to Game State
    # =========================================================================

    def _apply_move(self, action: GameAction, player: Player, game_state: GameState):
        """Tentatively apply a move action to the game state."""
        from_coord = tuple(action.data["from"])
        to_coord = tuple(action.data["to"])
        source_hex = game_state.get_hex(from_coord[0], from_coord[1])
        target_hex = game_state.get_hex(to_coord[0], to_coord[1])
        unit_type = UnitType(action.data["unit_type"])

        unit = next(
            u for u in source_hex.units
            if u.unit_type == unit_type and u.player == player
        )
        source_hex.remove_unit(unit)
        target_hex.add_unit(unit)

    def _apply_build(self, action: GameAction, player: Player, game_state: GameState):
        """Tentatively apply a build action."""
        coord = tuple(action.data["coord"])
        building_type = BuildingType(action.data["building_type"])
        hex_tile = game_state.get_hex(coord[0], coord[1])
        building = Building(building_type=building_type, built_this_turn=True)
        for i in range(3):
            if hex_tile.buildings[i] is None:
                hex_tile.buildings[i] = building
                break

    def _apply_produce(self, action: GameAction, player: Player, game_state: GameState):
        """Tentatively apply a produce action (unit appears next turn)."""
        # Just deduct cost; the unit spawns at start of next turn
        coord = tuple(action.data["coord"])
        building_type = BuildingType(action.data["building_type"])
        hex_tile = game_state.get_hex(coord[0], coord[1])
        for b in hex_tile.buildings:
            if b is not None and b.building_type == building_type:
                b.built_this_turn = True  # mark as produced this turn

    def _apply_sacrifice(self, action: GameAction, player: Player, game_state: GameState):
        """Apply a sacrifice action."""
        coord = tuple(action.data["coord"])
        unit_type = UnitType(action.data["unit_type"])
        sac_type = action.data["sacrifice_type"]
        hex_tile = game_state.get_hex(coord[0], coord[1])
        unit = next(
            u for u in hex_tile.units
            if u.unit_type == unit_type and u.player == player
        )
        unit.sacrifices_used.append(sac_type)

    def _reverse_action(self, action: GameAction, player: Player, game_state: GameState):
        """Reverse the effects of a tentative action."""
        if action.action_type == ActionType.MOVE:
            # Reverse the move
            from_coord = tuple(action.data["from"])
            to_coord = tuple(action.data["to"])
            source_hex = game_state.get_hex(from_coord[0], from_coord[1])
            target_hex = game_state.get_hex(to_coord[0], to_coord[1])
            unit_type = UnitType(action.data["unit_type"])
            unit = next(
                u for u in target_hex.units
                if u.unit_type == unit_type and u.player == player
            )
            target_hex.remove_unit(unit)
            source_hex.add_unit(unit)

        elif action.action_type == ActionType.BUILD:
            coord = tuple(action.data["coord"])
            building_type = BuildingType(action.data["building_type"])
            hex_tile = game_state.get_hex(coord[0], coord[1])
            for i in range(3):
                b = hex_tile.buildings[i]
                if b is not None and b.building_type == building_type:
                    hex_tile.buildings[i] = None
                    break

        elif action.action_type == ActionType.PRODUCE:
            coord = tuple(action.data["coord"])
            building_type = BuildingType(action.data["building_type"])
            hex_tile = game_state.get_hex(coord[0], coord[1])
            for b in hex_tile.buildings:
                if b is not None and b.building_type == building_type:
                    b.built_this_turn = False

        elif action.action_type == ActionType.SACRIFICE:
            coord = tuple(action.data["coord"])
            unit_type = UnitType(action.data["unit_type"])
            sac_type = action.data["sacrifice_type"]
            hex_tile = game_state.get_hex(coord[0], coord[1])
            unit = next(
                u for u in hex_tile.units
                if u.unit_type == unit_type and u.player == player
            )
            if sac_type in unit.sacrifices_used:
                unit.sacrifices_used.remove(sac_type)

    # =========================================================================
    # Matchmaking (TDD B.15)
    # =========================================================================

    def enqueue_player(self, player_id: int, elo_rating: int = STARTING_ELO) -> int:
        """
        Add a player to the matchmaking queue.
        Returns the player's position (1-indexed).
        """
        # Remove if already in queue
        self._matchmaking_queue = [
            e for e in self._matchmaking_queue if e.player_id != player_id
        ]
        entry = MatchmakingEntry(
            player_id=player_id,
            elo_rating=elo_rating,
            joined_at=time.time(),
        )
        self._matchmaking_queue.append(entry)
        return len(self._matchmaking_queue)

    def cancel_queue(self, player_id: int) -> bool:
        """Remove a player from the matchmaking queue."""
        before = len(self._matchmaking_queue)
        self._matchmaking_queue = [
            e for e in self._matchmaking_queue if e.player_id != player_id
        ]
        return len(self._matchmaking_queue) < before

    def try_pair(self) -> Optional[tuple[int, int]]:
        """
        Try to pair the first two players in the queue.
        Returns (player1_id, player2_id) if paired, None otherwise.
        """
        if len(self._matchmaking_queue) >= 2:
            p1 = self._matchmaking_queue.pop(0)
            p2 = self._matchmaking_queue.pop(0)
            # Randomly assign Red/Blue
            if random.random() < 0.5:
                return (p1.player_id, p2.player_id)
            else:
                return (p2.player_id, p1.player_id)
        return None

    def get_queue_position(self, player_id: int) -> Optional[int]:
        """Get a player's position in the queue (1-indexed)."""
        for i, entry in enumerate(self._matchmaking_queue):
            if entry.player_id == player_id:
                return i + 1
        return None

    # =========================================================================
    # Helpers
    # =========================================================================

    def _get_player_color(
        self, game_state: GameState, player_id: int
    ) -> Optional[Player]:
        """Map a player_id to their color in a game."""
        for color, ps in game_state.players.items():
            if ps.player_id == player_id:
                return color
        return None
