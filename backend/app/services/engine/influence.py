"""
Aether Hex — Influence BFS propagation system (TDD B.11).

Influence represents territorial control strength (0.00–1.00).
Recalculated once at the start of each player's turn via BFS from the Townhall.
"""

from collections import deque
from app.services.engine.constants import (
    Player, TileType, Hex,
    TOWNHALL_INFLUENCE, INFLUENCE_DECAY_PER_RING,
    INFLUENCE_MIN, INFLUENCE_MAX,
    WATCHTOWER_INFLUENCE_MULTIPLIER,
    UNIT_INFLUENCE_NORMAL, UNIT_INFLUENCE_UNPAID,
)
from app.services.engine.hexagon import hex_neighbors


def calculate_influence_bfs(
    player: Player,
    hexes: dict[tuple[int, int], Hex],
    maintenance_paid: bool = True,
):
    """
    Run BFS propagation from the player's Townhall through owned tiles.

    Algorithm (TDD B.11.1):
    1. Start at Townhall: influence = 1.00 (fixed).
    2. For each visited tile, iterate its 6 neighbors:
       - If neighbor is owned by same player and not yet visited:
         a. base_influence = current.influence - 0.05
         b. If neighbor has Watchtower: base_influence *= 2 (capped 1.00)
         c. Add unit contributions: +0.20 per unit (or +0.10 if maintenance unpaid)
         d. Clamp to [0.00, 1.00]
         e. Push to queue
    3. Any owned tile not reached by BFS → influence = 0.00

    Args:
        player: The player to calculate influence for
        hexes: The complete hex map dict
        maintenance_paid: If False, units contribute only 0.10 influence
    """
    unit_influence = UNIT_INFLUENCE_NORMAL if maintenance_paid else UNIT_INFLUENCE_UNPAID

    # Find the Townhall
    townhall_coord = None
    for coord, hex_tile in hexes.items():
        if hex_tile.tile_type == TileType.TOWNHALL and hex_tile.ownership == player:
            townhall_coord = coord
            break

    if townhall_coord is None:
        # No townhall found — set all owned tiles to 0 influence
        for hex_tile in hexes.values():
            if hex_tile.ownership == player:
                hex_tile.influence = 0.0
        return

    # BFS initialization
    visited: set[tuple[int, int]] = set()
    queue = deque()

    townhall_hex = hexes[townhall_coord]
    townhall_hex.influence = TOWNHALL_INFLUENCE
    visited.add(townhall_coord)
    queue.append(townhall_coord)

    while queue:
        current_coord = queue.popleft()
        current_hex = hexes[current_coord]

        for nx, ny in hex_neighbors(current_coord[0], current_coord[1]):
            if (nx, ny) not in hexes:
                continue
            if (nx, ny) in visited:
                continue

            neighbor = hexes[(nx, ny)]
            if neighbor.ownership != player:
                continue

            # Calculate base influence
            base = current_hex.influence - INFLUENCE_DECAY_PER_RING

            # Watchtower doubles the propagated value (capped at 1.00)
            if neighbor.has_watchtower():
                base *= WATCHTOWER_INFLUENCE_MULTIPLIER
                if base > INFLUENCE_MAX:
                    base = INFLUENCE_MAX

            # Add unit contributions
            unit_contrib = neighbor.unit_count * unit_influence
            total = base + unit_contrib

            # Clamp
            if total < INFLUENCE_MIN:
                total = INFLUENCE_MIN
            elif total > INFLUENCE_MAX:
                total = INFLUENCE_MAX

            neighbor.influence = total
            visited.add((nx, ny))
            queue.append((nx, ny))

    # Any owned tile NOT visited by BFS → influence 0.00
    for hex_tile in hexes.values():
        if hex_tile.ownership == player and hex_tile.coord not in visited:
            hex_tile.influence = 0.0


def get_influence_if_captured(
    coord: tuple[int, int],
    attacker: Player,
    hexes: dict[tuple[int, int], Hex],
) -> float:
    """
    Calculate influence_if_captured for combat formula (TDD B.9.2).

    = max(influence of attacker's adjacent friendly tiles) - 0.05
    If attacker has NO adjacent friendly tile → 0.00 (prevents deep-strike).

    Args:
        coord: The contested hex
        attacker: The attacking player
        hexes: The hex map
    """
    max_adjacent = 0.0
    has_adjacent = False

    for nx, ny in hex_neighbors(coord[0], coord[1]):
        if (nx, ny) not in hexes:
            continue
        neighbor = hexes[(nx, ny)]
        if neighbor.ownership == attacker:
            has_adjacent = True
            if neighbor.influence > max_adjacent:
                max_adjacent = neighbor.influence

    if not has_adjacent:
        return 0.0

    result = max_adjacent - 0.05
    return max(result, 0.0)
