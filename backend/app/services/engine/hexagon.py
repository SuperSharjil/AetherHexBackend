"""
Aether Hex — Hex grid math using double coordinates (x, y).

Flat-top hex grid. All functions operate on (x, y) tuples.
Double coordinate neighbors for flat-top hexes:
  N:  (0, -2),  NW: (-1, -1), NE: (1, -1)
  SW: (-1, 1),  SE: (1, 1),   S:  (0, 2)
"""

from app.services.engine.constants import MAP_MAX_ABS_X, MAP_MAX_SUM


# Six neighbor offsets for flat-top double coordinates
DIRECTIONS = [
    (0, -2),   # North
    (-1, -1),  # North-West
    (1, -1),   # North-East
    (-1, 1),   # South-West
    (1, 1),    # South-East
    (0, 2),    # South
]


def hex_neighbors(x: int, y: int) -> list[tuple[int, int]]:
    """Return the 6 adjacent hex coordinates for a given hex."""
    return [(x + dx, y + dy) for dx, dy in DIRECTIONS]


def hex_distance(x1: int, y1: int, x2: int, y2: int) -> int:
    """
    Hex distance between two hexes in double coordinates.

    Converts to axial (q, r) then cube coordinates for the distance formula:
      distance = max(|dq|, |dr|, |ds|)

    Conversion: q = x, r = (y - x) // 2
    """
    # Convert to axial
    q1, r1 = x1, (y1 - x1) // 2
    q2, r2 = x2, (y2 - x2) // 2

    # Convert to cube
    s1 = -q1 - r1
    s2 = -q2 - r2

    return max(abs(q1 - q2), abs(r1 - r2), abs(s1 - s2))


def is_valid_coord(x: int, y: int) -> bool:
    """Check if a coordinate is within the map bounds."""
    return abs(x) <= MAP_MAX_ABS_X and abs(x) + abs(y) <= MAP_MAX_SUM


def generate_map_coordinates() -> list[tuple[int, int]]:
    """
    Generate all valid hex coordinates for the pill-shaped map.

    Bounds: |x| <= 5 AND |x| + |y| <= 18
    """
    tiles = []
    for x in range(-MAP_MAX_ABS_X, MAP_MAX_ABS_X + 1):
        max_y = MAP_MAX_SUM - abs(x)
        for y in range(-max_y, max_y + 1):
            # Double coords: x and y must have same parity
            if (x % 2) == (y % 2):
                tiles.append((x, y))
    return tiles


def hex_ring(center_x: int, center_y: int, radius: int) -> list[tuple[int, int]]:
    """
    Return all hexes exactly `radius` distance from center.
    Uses cube-coordinate ring algorithm.
    """
    if radius == 0:
        return [(center_x, center_y)]

    # Convert center to cube
    q_center = center_x
    r_center = (center_y - center_x) // 2
    s_center = -q_center - r_center

    results = []
    # Start at the hex radius steps away in the +q direction
    q = q_center + radius
    r = r_center
    s = s_center - radius

    # Six directions in cube coords
    cube_dirs = [
        (-1, 0, 1), (-1, 1, 0), (0, 1, -1),
        (1, 0, -1), (1, -1, 0), (0, -1, 1),
    ]

    for dq, dr, ds in cube_dirs:
        for _ in range(radius):
            # Convert back to double coords
            x = q
            y = 2 * r + q  # inverse: r = (y - x) // 2 => y = 2*r + x
            if is_valid_coord(x, y):
                results.append((x, y))
            q += dq
            r += dr
            s += ds

    return results


def hexes_within_range(center_x: int, center_y: int, range_: int) -> set[tuple[int, int]]:
    """Return all hexes within `range_` distance (inclusive)."""
    results = set()
    for r in range(range_ + 1):
        for coord in hex_ring(center_x, center_y, r):
            results.add(coord)
    return results


def get_adjacent_tiles(x: int, y: int) -> list[tuple[int, int]]:
    """Return valid adjacent hex coordinates (filtered by map bounds)."""
    return [(nx, ny) for nx, ny in hex_neighbors(x, y) if is_valid_coord(nx, ny)]


def hex_line(x1: int, y1: int, x2: int, y2: int) -> list[tuple[int, int]]:
    """
    Return hexes along the straight line from A to B (for movement visualization).
    Uses cube-coordinate lerp.
    """
    dist = hex_distance(x1, y1, x2, y2)
    if dist == 0:
        return [(x1, y1)]

    # Convert to cube
    q1, r1 = x1, (y1 - x1) // 2
    q2, r2 = x2, (y2 - x2) // 2
    s1, s2 = -q1 - r1, -q2 - r2

    results = []
    for i in range(dist + 1):
        t = i / dist
        q = round(q1 + (q2 - q1) * t)
        r = round(r1 + (r2 - r1) * t)
        s = round(s1 + (s2 - s1) * t)

        # Fix rounding errors: ensure q + r + s = 0
        q_diff = abs(q - (q1 + (q2 - q1) * t))
        r_diff = abs(r - (r1 + (r2 - r1) * t))
        s_diff = abs(s - (s1 + (s2 - s1) * t))

        if q_diff > r_diff and q_diff > s_diff:
            q = -r - s
        elif r_diff > s_diff:
            r = -q - s
        else:
            s = -q - r

        # Convert back to double
        x = q
        y = 2 * r + q
        if is_valid_coord(x, y):
            results.append((x, y))

    return results
