"""
Aether Hex — Seeded deterministic map generation (TDD B.2).

Class-based, no global mutable state. Same seed always produces identical map.
"""

import random
from app.services.engine.constants import (
    Biome, Player, TileType, Hex,
    RED_START, BLUE_START, AETHER_WELL_POS,
    CRYSTAL_PER_HALF,
    WATER_CLUSTER_MIN_SIZE, WATER_CLUSTER_MAX_SIZE,
    FOREST_PER_HALF, MOUNTAIN_PER_HALF, DESERT_PER_HALF,
    POSSIBLE_CRYSTAL_POSITIONS,
)
from app.services.engine.hexagon import (
    generate_map_coordinates, hex_neighbors,
)


class MapGenerator:
    """
    Deterministic map generator using a 6-digit seed.

    Usage:
        gen = MapGenerator(seed=123456)
        hex_map = gen.generate()  # -> dict[(x,y), Hex]
    """

    def __init__(self, seed: int):
        self.seed = seed

    def _rng(self, salt: int) -> random.Random:
        """Deterministic RNG per subsystem. Same formula as original code."""
        return random.Random(9 * self.seed + 7 * salt)

    def generate(self) -> dict[tuple[int, int], Hex]:
        """
        Generate the full map. Returns dict keyed by (x, y) tuple.

        Generation order per TDD B.2:
        1. Place special tiles (Aether Well, Townhalls)
        2. Place Crystal biomes
        3. Place Water clusters
        4. Place terrain biomes (Forest, Mountain, Desert)
        5. Fill remaining with Plains
        """
        # Initialize all tiles as Plains
        all_coords = generate_map_coordinates()
        hex_map: dict[tuple[int, int], Hex] = {}
        for x, y in all_coords:
            hex_map[(x, y)] = Hex(x=x, y=y, biome=Biome.PLAIN)

        # Track available tiles for random placement
        available: set[tuple[int, int]] = set(all_coords)

        # 1. Place special tiles
        self._place_aether_well(hex_map, available)
        self._place_townhalls(hex_map, available)

        # 2. Place crystals
        self._place_crystals(hex_map, available)

        # 3. Place water clusters
        self._place_water(hex_map, available)

        # 4-5. Place terrain biomes and fill with Plains
        self._place_terrain(hex_map, available)

        return hex_map

    def _place_special_tile(
        self, hex_map: dict, available: set,
        x: int, y: int, tile_type: TileType, owner: Player
    ):
        """Place a special tile and force its 6 adjacent tiles to Plains."""
        tile = hex_map[(x, y)]
        tile.tile_type = tile_type
        tile.ownership = owner
        tile.biome = Biome.PLAIN
        if tile_type == TileType.TOWNHALL:
            tile.buildings[0] = None  # Will be set by engine when game starts
            tile.influence = 1.00
        available.discard((x, y))

        # Force 6 adjacent to Plains
        for nx, ny in hex_neighbors(x, y):
            if (nx, ny) in hex_map:
                adj = hex_map[(nx, ny)]
                if adj.tile_type == TileType.NORMAL:
                    adj.biome = Biome.PLAIN
                    adj.ownership = owner
                available.discard((nx, ny))

    def _place_aether_well(self, hex_map: dict, available: set):
        """Place the Aether Well at (0, 0) and set 6 adjacent tiles to Plains."""
        self._place_special_tile(
            hex_map, available,
            AETHER_WELL_POS[0], AETHER_WELL_POS[1],
            TileType.AETHER_WELL, Player.NEUTRAL
        )

    def _place_townhalls(self, hex_map: dict, available: set):
        """Place Red and Blue Townhalls with their adjacent Plains zones."""
        # Red Townhall at (0, 12)
        self._place_special_tile(
            hex_map, available,
            RED_START[0], RED_START[1],
            TileType.TOWNHALL, Player.RED
        )

        # Blue Townhall at (0, -12)
        self._place_special_tile(
            hex_map, available,
            BLUE_START[0], BLUE_START[1],
            TileType.TOWNHALL, Player.BLUE
        )

    def _place_crystals(self, hex_map: dict, available: set):
        """Place 3 Crystal biomes per half (y>0 and y<0), total 6."""
        rng = self._rng(21)
        for y_positive in [True, False]:
            # Filter to positions within this half that are available
            candidates = [
                pos for pos in POSSIBLE_CRYSTAL_POSITIONS
                if pos in available
                and ((pos[1] > 0) if y_positive else (pos[1] < 0))
            ]
            rng.shuffle(candidates)
            for pos in candidates[:CRYSTAL_PER_HALF]:
                x, y = pos
                hex_map[(x, y)].biome = Biome.CRYSTAL
                available.discard((x, y))

    def _place_water(self, hex_map: dict, available: set):
        """Place 1 water cluster per quadrant (4 total). Each cluster: 3-6 tiles."""
        rng = self._rng(17)
        quadrants = [
            (True, True),    # +x, +y
            (True, False),   # +x, -y
            (False, True),   # -x, +y
            (False, False),  # -x, -y
        ]

        for x_pos, y_pos in quadrants:
            # Find tiles in this quadrant
            quadrant_tiles = [
                t for t in available
                if (t[0] > 0 if x_pos else t[0] < 0)
                and (t[1] > 0 if y_pos else t[1] < 0)
            ]
            if not quadrant_tiles:
                continue

            rng.shuffle(quadrant_tiles)
            cluster_size = rng.randint(WATER_CLUSTER_MIN_SIZE, WATER_CLUSTER_MAX_SIZE)

            # Start with first random tile
            seed_tile = quadrant_tiles[0]
            cluster = {seed_tile}
            frontier = [seed_tile]

            # Expand by random adjacent picks
            attempts = 0
            while len(cluster) < cluster_size and frontier and attempts < 50:
                attempts += 1
                current = rng.choice(frontier)
                neighbors = [
                    n for n in hex_neighbors(current[0], current[1])
                    if n in available and n not in cluster
                ]
                if neighbors:
                    chosen = rng.choice(neighbors)
                    cluster.add(chosen)
                    frontier.append(chosen)
                else:
                    frontier.remove(current)

            # Apply water to cluster
            for x, y in cluster:
                hex_map[(x, y)].biome = Biome.WATER
                available.discard((x, y))

    def _place_terrain(self, hex_map: dict, available: set):
        """Place Forest, Mountain, Desert per half, fill remaining with Plains."""
        rng = self._rng(34)
        terrain_counts = {
            Biome.FOREST: FOREST_PER_HALF,
            Biome.MOUNTAIN: MOUNTAIN_PER_HALF,
            Biome.DESERT: DESERT_PER_HALF,
        }

        for y_positive in [True, False]:
            if y_positive:
                half_tiles = [t for t in available if t[1] > 0]
            else:
                half_tiles = [t for t in available if t[1] < 0]
            for biome, count in terrain_counts.items():
                rng.shuffle(half_tiles)
                placed = 0
                for t in half_tiles:
                    if placed >= count:
                        break
                    if t in available:
                        hex_map[t].biome = biome
                        available.discard(t)
                        placed += 1

        # Remaining tiles stay Plains (already initialized as such)
