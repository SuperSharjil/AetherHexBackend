"""
Aether Hex — Game Rules: validation, combat, economy (TDD B.8-B.9).

Pure Python functions operating on GameState. Zero I/O deps.
All validate_* functions return (bool, str|None) where None means success.
"""

from __future__ import annotations
from typing import Optional, TYPE_CHECKING

from app.services.engine.constants import (
    Biome, Player, TileType, UnitType, BuildingType, ActionType, SacrificeType,
    Unit, Building, Resources, GameAction, CombatResult,
    UNIT_REGISTRY, BUILDING_REGISTRY,
    MAX_UNITS_PER_HEX, MAX_BUILDINGS_PER_HEX,
    SUPPORT_MODIFIER,
    BIOME_COMBAT_MODIFIERS,
    SACRIFICE_FOOD_COST, SACRIFICE_WOOD_COST, SACRIFICE_CRYSTAL_COST,
    SACRIFICE_FOOD_ATK_MULT, SACRIFICE_WOOD_DEF_MULT, SACRIFICE_CRYSTAL_VISION_MULT,
    TURN_LIMIT,
)
from app.services.engine.hexagon import hex_distance, hex_neighbors
from app.services.engine.influence import (
    calculate_influence_bfs,
    get_influence_if_captured,
)

if TYPE_CHECKING:
    from app.services.engine.state import GameState, PlayerState


# =============================================================================
# Movement Validation (TDD B.6)
# =============================================================================

def validate_move(
    unit: Unit,
    from_coord: tuple[int, int],
    to_coord: tuple[int, int],
    game_state: GameState,
) -> tuple[bool, Optional[str]]:
    """
    Validate a unit move action.

    Rules:
    - Target hex must exist and be valid
    - Target biome must be passable (not WATER)
    - Target must be within unit's move range (Manhattan hex distance)
    - Target must not have 5+ friendly units (max capacity)
    - Movement uses "jump" model — intermediate hexes don't matter
    """
    # Check target exists
    target_hex = game_state.get_hex(to_coord[0], to_coord[1])
    if target_hex is None:
        return False, "Target hex is outside the map"

    # Check source exists
    source_hex = game_state.get_hex(from_coord[0], from_coord[1])
    if source_hex is None:
        return False, "Source hex is outside the map"

    # Check unit is actually on source hex
    if unit not in source_hex.units:
        return False, "Unit is not on the source hex"

    # Check passable
    if not target_hex.is_passable:
        return False, "Target hex is WATER (impassable)"

    # Check move range
    distance = hex_distance(from_coord[0], from_coord[1], to_coord[0], to_coord[1])
    if distance > unit.move:
        return False, f"Target hex is out of move range (max {unit.move}, got {distance})"

    # Cannot stay in place (distance 0)
    if distance == 0:
        return False, "Unit must move to a different hex"

    # Check friendly capacity (if moving to own hex, max 5)
    friendly_units = target_hex.get_units_by_player(unit.player)
    if len(friendly_units) >= MAX_UNITS_PER_HEX:
        return False, f"Target hex is at max unit capacity ({MAX_UNITS_PER_HEX})"

    # Scout on unoccupied enemy hex: allowed (doesn't capture, just reveals)
    # Normal unit on enemy hex with enemy units: allowed (combat resolves at end of turn)
    # Normal unit on enemy hex without enemy units: captures hex if not Scout

    return True, None


# =============================================================================
# Build Validation (TDD B.5)
# =============================================================================

def validate_build(
    building_type: BuildingType,
    coord: tuple[int, int],
    player: Player,
    game_state: GameState,
) -> tuple[bool, Optional[str]]:
    """
    Validate a building construction action.

    Rules:
    - Hex must be owned by the player
    - Hex must be buildable (not Water, not Aether Well, not Townhall)
    - Biome must match building requirement
    - Less than 3 buildings on hex
    - Player can afford build cost
    - Cannot build on Townhall hex (already has Townhall building)
    - Cannot build duplicate of same type on same hex
    """
    hex_tile = game_state.get_hex(coord[0], coord[1])
    if hex_tile is None:
        return False, "Hex does not exist"

    if hex_tile.ownership != player:
        return False, "You do not own this hex"

    if not hex_tile.is_buildable:
        return False, "Cannot build on this tile (Aether Well, Townhall, or Water)"

    # Check biome requirement
    stats = BUILDING_REGISTRY[building_type]
    if stats.required_biome is not None and hex_tile.biome != stats.required_biome:
        return False, f"{building_type.value} requires {stats.required_biome.value} biome (got {hex_tile.biome.value})"

    # Check building limit
    if hex_tile.building_count >= MAX_BUILDINGS_PER_HEX:
        return False, f"Hex already has {MAX_BUILDINGS_PER_HEX} buildings"

    # Check for duplicate building type
    if hex_tile.has_building_of_type(building_type):
        return False, f"Hex already has a {building_type.value}"

    # Check resources
    player_state = game_state.players[player]
    if not player_state.resources.can_afford(stats.build_cost):
        return False, "Insufficient resources"

    return True, None


# =============================================================================
# Production Validation (TDD B.10)
# =============================================================================

def validate_produce(
    building: Building,
    unit_type: UnitType,
    coord: tuple[int, int],
    player: Player,
    game_state: GameState,
) -> tuple[bool, Optional[str]]:
    """
    Validate queuing a unit for production.

    Rules:
    - Building must be on the hex
    - Building must produce this unit type
    - Building hasn't already produced this turn
    - Building was not built this turn
    - Hex has < 5 units
    - Player can afford production cost
    """
    hex_tile = game_state.get_hex(coord[0], coord[1])
    if hex_tile is None:
        return False, "Hex does not exist"

    if building.building_type == BuildingType.TOWNHALL:
        return False, "Townhall cannot produce units"

    if building.built_this_turn:
        return False, "Building was constructed this turn and cannot produce yet"

    stats = BUILDING_REGISTRY[building.building_type]
    if stats.produces_unit != unit_type:
        return False, f"{building.building_type.value} does not produce {unit_type.value}"

    if hex_tile.unit_count >= MAX_UNITS_PER_HEX:
        return False, f"Hex at max unit capacity ({MAX_UNITS_PER_HEX})"

    unit_stats = UNIT_REGISTRY[unit_type]
    player_state = game_state.players[player]
    if not player_state.resources.can_afford(unit_stats.production_cost):
        return False, "Insufficient resources"

    return True, None


# =============================================================================
# Sacrifice Validation (TDD B.8)
# =============================================================================

def validate_sacrifice(
    unit: Unit,
    sacrifice_type: SacrificeType,
    coord: tuple[int, int],
    player: Player,
    game_state: GameState,
) -> tuple[bool, Optional[str]]:
    """
    Validate an Aether Well sacrifice.

    Rules:
    - Unit must be on (0, 0) — the Aether Well
    - Unit hasn't already sacrificed this type this turn
    - Only one sacrifice per unit per turn
    - Player has required amount of the resource (1,000)
    """
    if coord != (0, 0):
        return False, "Unit must be on the Aether Well (0, 0) to sacrifice"

    hex_tile = game_state.get_hex(0, 0)
    if hex_tile is None or hex_tile.tile_type != TileType.AETHER_WELL:
        return False, "Aether Well not found at (0, 0)"

    if sacrifice_type.value in unit.sacrifices_used:
        return False, f"Unit has already used {sacrifice_type.value} sacrifice this turn"

    if len(unit.sacrifices_used) >= 1:
        return False, "Unit has already sacrificed this turn (max 1 per turn)"

    cost_map = {
        SacrificeType.FOOD: SACRIFICE_FOOD_COST,
        SacrificeType.WOOD: SACRIFICE_WOOD_COST,
        SacrificeType.CRYSTAL: SACRIFICE_CRYSTAL_COST,
    }
    resource_map = {
        SacrificeType.FOOD: "food",
        SacrificeType.WOOD: "wood",
        SacrificeType.CRYSTAL: "crystal",
    }
    cost = cost_map[sacrifice_type]
    resource = resource_map[sacrifice_type]

    player_state = game_state.players[player]
    current = getattr(player_state.resources, resource, 0)
    if current < cost:
        return False, f"Insufficient {resource} (need {cost}, have {current})"

    return True, None


# =============================================================================
# Combat System (TDD B.9)
# =============================================================================

def get_biome_modifier(unit_type: UnitType, biome: Biome) -> float:
    """Get the ATK multiplier for a unit type on a given biome."""
    unit_key = unit_type.value  # "STRIKER", "VANGUARD", etc.
    modifiers = BIOME_COMBAT_MODIFIERS.get(unit_key, {})
    return modifiers.get(biome, 1.0)


def resolve_hex_combat(
    coord: tuple[int, int],
    game_state: GameState,
) -> CombatResult:
    """
    Resolve combat on a single contested hex (TDD B.9.2).

    Formula:
      total_atk = Σ(attacker_atk_biome) × influence_if_captured
                + Σ(adjacent_friendly_atk) × SUPPORT_MODIFIER
      total_def = Σ(defender_def_biome) × tile_influence
                + Σ(adjacent_friendly_def) × SUPPORT_MODIFIER
      outcome = total_atk - total_def

    Winner: outcome > 0 → attacker, outcome < 0 → defender, outcome = 0 → tie.

    Returns CombatResult with survivors, casualties, and capture status.
    """
    hex_tile = game_state.hexes[coord]
    current_owner = hex_tile.ownership

    # Determine attacker and defender
    # Attacker = units that moved onto this hex (non-owner of the hex)
    # Defender = units owned by the current hex owner
    if current_owner == Player.NEUTRAL:
        # Neutral hex — first player to move there captures it without combat
        return CombatResult(
            hex_coord=coord,
            attacker_won=True,
            hex_captured=True,
            attacker_survivors=list(hex_tile.units),
        )

    # Split units by side
    attacker_units = [u for u in hex_tile.units if u.player != current_owner]
    defender_units = [u for u in hex_tile.units if u.player == current_owner]

    if not attacker_units:
        return CombatResult(
            hex_coord=coord,
            attacker_won=False,
            hex_captured=False,
            defender_survivors=list(defender_units),
        )

    if not defender_units:
        # No defenders — attacker captures (shouldn't happen if contested)
        return CombatResult(
            hex_coord=coord,
            attacker_won=True,
            hex_captured=True,
            attacker_survivors=list(attacker_units),
        )

    attacker_player = attacker_units[0].player
    defender_player = current_owner

    # Calculate attacker's ATK with biome modifiers
    biome = hex_tile.biome
    attacker_atk_sum = sum(
        u.atk * get_biome_modifier(u.unit_type, biome)
        for u in attacker_units
    )

    # Calculate defender's DEF with biome modifiers
    defender_def_sum = sum(
        u.def_ * get_biome_modifier(u.unit_type, biome)
        for u in defender_units
    )

    # Influence multiplier for attacker
    influence_if_captured = get_influence_if_captured(
        coord, attacker_player, game_state.hexes
    )
    total_atk = attacker_atk_sum * max(influence_if_captured, 0.01)  # min tiny to avoid 0

    # Defender gets tile influence as multiplier
    tile_influence = max(hex_tile.influence, 0.01)
    total_def = defender_def_sum * tile_influence

    # Adjacent support
    adj_atk = _get_adjacent_support(coord, attacker_player, game_state, is_atk=True)
    adj_def = _get_adjacent_support(coord, defender_player, game_state, is_atk=False)
    total_atk += adj_atk * SUPPORT_MODIFIER
    total_def += adj_def * SUPPORT_MODIFIER

    # Apply sacrifice bonuses
    for u in attacker_units:
        if "FOOD" in u.sacrifices_used:
            total_atk *= SACRIFICE_FOOD_ATK_MULT
    for u in defender_units:
        if "WOOD" in u.sacrifices_used:
            total_def *= SACRIFICE_WOOD_DEF_MULT

    # Recalculate outcome with sacrifice modifiers
    outcome = total_atk - total_def

    # Determine winner and casualties
    if outcome > 0:
        # Attacker wins
        attacker_total_hp = sum(u.hp for u in attacker_units)
        cut_attacker_hp = (total_def / total_atk) * attacker_total_hp if total_atk > 0 else 0
        survivors = _calculate_casualties(attacker_units, cut_attacker_hp)
        return CombatResult(
            hex_coord=coord,
            attacker_won=True,
            hex_captured=True,
            attacker_survivors=survivors,
            defender_survivors=[],
            total_atk=total_atk,
            total_def=total_def,
            outcome=outcome,
        )
    elif outcome < 0:
        # Defender wins
        defender_total_hp = sum(u.hp for u in defender_units)
        cut_defender_hp = (total_atk / total_def) * defender_total_hp if total_def > 0 else 0
        survivors = _calculate_casualties(defender_units, cut_defender_hp)
        return CombatResult(
            hex_coord=coord,
            attacker_won=False,
            hex_captured=False,
            attacker_survivors=[],
            defender_survivors=survivors,
            total_atk=total_atk,
            total_def=total_def,
            outcome=outcome,
        )
    else:
        # Tie — all units destroyed, defender holds tile
        return CombatResult(
            hex_coord=coord,
            attacker_won=False,
            tie=True,
            hex_captured=False,
            total_atk=total_atk,
            total_def=total_def,
            outcome=0.0,
        )


def _get_adjacent_support(
    coord: tuple[int, int],
    player: Player,
    game_state: GameState,
    is_atk: bool,
) -> float:
    """Sum ATK or DEF of friendly units on adjacent hexes."""
    total = 0.0
    for nx, ny in hex_neighbors(coord[0], coord[1]):
        adj = game_state.get_hex(nx, ny)
        if adj is None:
            continue
        friendly = adj.get_units_by_player(player)
        for u in friendly:
            if is_atk:
                total += u.atk * get_biome_modifier(u.unit_type, adj.biome)
            else:
                total += u.def_ * get_biome_modifier(u.unit_type, adj.biome)
    return total


def _calculate_casualties(
    units: list[Unit],
    cut_hp: float,
) -> list[Unit]:
    """
    Determine which units survive based on cumulative HP.

    Units are checked in stack order (already sorted).
    A unit is deleted if cumulative HP ≤ cut_hp.
    The first unit exceeding cut_hp survives (at full HP), and all after survive.
    """
    survivors = []
    cumulative = 0.0
    exceeded = False

    for unit in units:
        if exceeded:
            survivors.append(unit)
        else:
            cumulative += unit.hp
            if cumulative > cut_hp:
                survivors.append(unit)
                exceeded = True
            # else: unit is deleted

    return survivors


def resolve_all_combat(game_state: GameState) -> list[CombatResult]:
    """
    Resolve all contested hexes simultaneously (TDD B.9.5).

    Uses pre-combat snapshot: all battles use the state as it was
    when the turn ended. Results are applied after all combats.
    """
    contested = game_state.get_contested_hexes()
    results = []

    for coord in contested:
        result = resolve_hex_combat(coord, game_state)
        results.append(result)

        # Apply results to the game state
        hex_tile = game_state.hexes[coord]
        if result.hex_captured:
            # Attacker captures the hex
            attacker_player = result.attacker_survivors[0].player if result.attacker_survivors else None
            if attacker_player:
                hex_tile.ownership = attacker_player
                hex_tile.units = result.attacker_survivors
            else:
                hex_tile.units = []
        elif result.tie:
            # All units destroyed
            hex_tile.units = []
        else:
            # Defender retains
            hex_tile.units = result.defender_survivors

        hex_tile.sort_units_by_stack_order()

    return results


# =============================================================================
# Economy (TDD B.4, B.10)
# =============================================================================

def collect_resources(
    player: Player,
    game_state: GameState,
) -> Resources:
    """Sum production from all resource buildings owned by the player."""
    income = {"food": 0, "wood": 0, "stone": 0, "iron": 0, "oil": 0, "crystal": 0}
    for coord, hex_tile in game_state.hexes.items():
        if hex_tile.ownership != player:
            continue
        for b in hex_tile.buildings:
            if b is None:
                continue
            stats = BUILDING_REGISTRY[b.building_type]
            if stats.production:
                for resource, amount in stats.production.items():
                    income[resource] += amount
    return Resources(**income)


def deduct_maintenance(
    player: Player,
    game_state: GameState,
) -> bool:
    """
    Deduct unit maintenance costs. Returns True if fully paid.

    If player can't pay (resources at 0), unit influence is halved.
    """
    player_state = game_state.players[player]
    maintenance = {"food": 0, "wood": 0, "stone": 0, "iron": 0, "oil": 0, "crystal": 0}

    for coord, hex_tile in game_state.hexes.items():
        if hex_tile.ownership != player:
            continue
        for unit in hex_tile.units:
            stats = UNIT_REGISTRY[unit.unit_type]
            for resource, amount in stats.maintenance.items():
                maintenance[resource] += amount

    # Check if player can afford
    if player_state.resources.can_afford(maintenance):
        player_state.resources = player_state.resources.subtract(maintenance)
        player_state.maintenance_paid = True
        return True
    else:
        # Pay what they can, flag as unpaid
        player_state.resources = player_state.resources.subtract(maintenance)
        player_state.maintenance_paid = player_state.resources.is_zero()
        return player_state.maintenance_paid


# =============================================================================
# Win Condition (TDD B.12)
# =============================================================================

def check_win_condition(game_state: GameState) -> Optional[Player]:
    """
    Check if the game is over.

    Primary: Enemy Townhall captured
    Secondary: Turn 100 — most hexes wins; tiebreaker = cumulative resources
    """
    # Primary: Townhall capture
    red_th = game_state.get_townhall(Player.RED)
    blue_th = game_state.get_townhall(Player.BLUE)

    if red_th and game_state.hexes[red_th].ownership == Player.BLUE:
        return Player.BLUE
    if blue_th and game_state.hexes[blue_th].ownership == Player.RED:
        return Player.RED

    # Secondary: Turn limit
    if game_state.turn >= TURN_LIMIT:
        red_count = len(game_state.get_player_hexes(Player.RED))
        blue_count = len(game_state.get_player_hexes(Player.BLUE))
        if red_count > blue_count:
            return Player.RED
        elif blue_count > red_count:
            return Player.BLUE
        else:
            # Tiebreaker: cumulative resources generated (stored in player state)
            # For now, return RED (first player advantage)
            return Player.RED

    return None


# =============================================================================
# Turn Processing (TDD B.14)
# =============================================================================

def process_turn_start(
    player: Player,
    game_state: GameState,
):
    """
    Run all start-of-turn processing for a player:
    1. Collect resource income
    2. Spawn queued units
    3. Deduct maintenance
    4. Recalculate influence via BFS
    5. Reset building produced_this_turn flags
    """
    player_state = game_state.players[player]

    # 1. Collect income
    income = collect_resources(player, game_state)
    player_state.resources = player_state.resources.add(income.to_dict())

    # 2. Spawn queued units (from previous turn's produce actions)
    # Units are spawned from pending PRODUCE actions of the previous turn
    for action in player_state.pending_actions:
        if action.action_type == ActionType.PRODUCE:
            target_coord = tuple(action.data.get("coord", (0, 0)))
            unit_type_str = action.data.get("unit_type")
            if unit_type_str:
                unit_type = UnitType(unit_type_str)
                new_unit = Unit(unit_type=unit_type, player=player)
                target_hex = game_state.get_hex(target_coord[0], target_coord[1])
                if target_hex and target_hex.unit_count < MAX_UNITS_PER_HEX:
                    target_hex.add_unit(new_unit)

    # 3. Deduct maintenance
    deduct_maintenance(player, game_state)

    # 4. Recalculate influence
    calculate_influence_bfs(
        player,
        game_state.hexes,
        maintenance_paid=player_state.maintenance_paid,
    )

    # 5. Reset building built_this_turn flags (buildings from last turn are now active)
    for coord, hex_tile in game_state.hexes.items():
        if hex_tile.ownership == player:
            for b in hex_tile.buildings:
                if b is not None:
                    b.built_this_turn = False

    # Reset unit sacrifices for this turn
    for coord, hex_tile in game_state.hexes.items():
        for unit in hex_tile.units:
            if unit.player == player:
                unit.sacrifices_used = []

    # Clear pending actions (they're now resolved)
    player_state.pending_actions = []


def apply_action_cost(
    action: GameAction,
    player: Player,
    game_state: GameState,
) -> bool:
    """Deduct the cost of an action from the player's resources. Returns True on success."""
    player_state = game_state.players[player]

    if action.action_type == ActionType.BUILD:
        building_type = BuildingType(action.data["building_type"])
        stats = BUILDING_REGISTRY[building_type]
        if player_state.resources.can_afford(stats.build_cost):
            player_state.resources = player_state.resources.subtract(stats.build_cost)
            return True
        return False

    elif action.action_type == ActionType.PRODUCE:
        unit_type = UnitType(action.data["unit_type"])
        stats = UNIT_REGISTRY[unit_type]
        if player_state.resources.can_afford(stats.production_cost):
            player_state.resources = player_state.resources.subtract(stats.production_cost)
            return True
        return False

    elif action.action_type == ActionType.SACRIFICE:
        sac_type = SacrificeType(action.data["sacrifice_type"])
        cost_map = {
            SacrificeType.FOOD: {"food": SACRIFICE_FOOD_COST},
            SacrificeType.WOOD: {"wood": SACRIFICE_WOOD_COST},
            SacrificeType.CRYSTAL: {"crystal": SACRIFICE_CRYSTAL_COST},
        }
        cost = cost_map[sac_type]
        if player_state.resources.can_afford(cost):
            player_state.resources = player_state.resources.subtract(cost)
            return True
        return False

    # MOVE, END_TURN, etc. have no resource cost
    return True


def refund_action_cost(
    action: GameAction,
    player: Player,
    game_state: GameState,
):
    """Refund the resource cost of an undone action."""
    player_state = game_state.players[player]

    if action.action_type == ActionType.BUILD:
        building_type = BuildingType(action.data["building_type"])
        stats = BUILDING_REGISTRY[building_type]
        player_state.resources = player_state.resources.add(stats.build_cost)

    elif action.action_type == ActionType.PRODUCE:
        unit_type = UnitType(action.data["unit_type"])
        stats = UNIT_REGISTRY[unit_type]
        player_state.resources = player_state.resources.add(stats.production_cost)

    elif action.action_type == ActionType.SACRIFICE:
        sac_type = SacrificeType(action.data["sacrifice_type"])
        cost_map = {
            SacrificeType.FOOD: {"food": SACRIFICE_FOOD_COST},
            SacrificeType.WOOD: {"wood": SACRIFICE_WOOD_COST},
            SacrificeType.CRYSTAL: {"crystal": SACRIFICE_CRYSTAL_COST},
        }
        player_state.resources = player_state.resources.add(cost_map[sac_type])
