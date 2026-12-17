"""
Aether Hex — Core game constants, enums, dataclasses, and type definitions.

This file is the single source of truth for all tunable gameplay values.
Engine code depends ONLY on this module; it has zero FastAPI/SQLAlchemy deps.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# =============================================================================
# Enums
# =============================================================================

class Biome(str, Enum):
    """Terrain type for a hex tile. Only 6 biomes exist."""
    PLAIN = "PLAIN"
    FOREST = "FOREST"
    MOUNTAIN = "MOUNTAIN"
    DESERT = "DESERT"
    CRYSTAL = "CRYSTAL"
    WATER = "WATER"


class Player(str, Enum):
    """Owner / player identity."""
    RED = "RED"
    BLUE = "BLUE"
    NEUTRAL = "NEUTRAL"


class TileType(str, Enum):
    """Special tile classification (separate from biome)."""
    NORMAL = "NORMAL"
    AETHER_WELL = "AETHER_WELL"
    TOWNHALL = "TOWNHALL"


class UnitType(str, Enum):
    """The four unit archetypes."""
    STRIKER = "STRIKER"
    VANGUARD = "VANGUARD"
    ARTILLERY = "ARTILLERY"
    SCOUT = "SCOUT"


class BuildingType(str, Enum):
    """All 14 building types (including Townhall)."""
    FARM = "FARM"
    FORAGER_HUT = "FORAGER_HUT"
    LUMBER_CAMP = "LUMBER_CAMP"
    QUARRY = "QUARRY"
    IRON_MINE = "IRON_MINE"
    OIL_RIG = "OIL_RIG"
    CRYSTAL_MINE = "CRYSTAL_MINE"
    BARRACKS = "BARRACKS"
    GARRISON = "GARRISON"
    FOUNDRY = "FOUNDRY"
    STABLES = "STABLES"
    WATCHTOWER = "WATCHTOWER"
    DECOY_FOUNDATION = "DECOY_FOUNDATION"
    TOWNHALL = "TOWNHALL"


class ResourceType(str, Enum):
    """The six primary resources."""
    FOOD = "food"
    WOOD = "wood"
    STONE = "stone"
    IRON = "iron"
    OIL = "oil"
    CRYSTAL = "crystal"


class ActionType(str, Enum):
    """All player and system action types (TDD B.21)."""
    MOVE = "MOVE"
    BUILD = "BUILD"
    SACRIFICE = "SACRIFICE"
    PRODUCE = "PRODUCE"
    END_TURN = "END_TURN"
    SURRENDER = "SURRENDER"
    UNDO = "UNDO"
    PAUSE_REQUEST = "PAUSE_REQUEST"
    PAUSE_ACCEPT = "PAUSE_ACCEPT"
    PAUSE_REFUSE = "PAUSE_REFUSE"
    PAUSE_EXTEND = "PAUSE_EXTEND"
    PAUSE_EXTEND_ACCEPT = "PAUSE_EXTEND_ACCEPT"
    PAUSE_EXTEND_COUNTER = "PAUSE_EXTEND_COUNTER"
    EMOJI = "EMOJI"
    COMBAT = "COMBAT"


class GameStatus(str, Enum):
    WAITING = "WAITING"
    ACTIVE = "ACTIVE"
    FINISHED = "FINISHED"
    ABANDONED = "ABANDONED"
    PAUSED = "PAUSED"


class SacrificeType(str, Enum):
    FOOD = "FOOD"
    WOOD = "WOOD"
    CRYSTAL = "CRYSTAL"


# =============================================================================
# Tunable Constants (TDD Appendix D)
# =============================================================================

# --- Map ---
MAP_MAX_ABS_X = 5
MAP_MAX_SUM = 18
RED_START = (0, 12)
BLUE_START = (0, -12)
AETHER_WELL_POS = (0, 0)
CRYSTAL_PER_HALF = 3
WATER_CLUSTERS_PER_QUADRANT = 1
WATER_CLUSTER_MIN_SIZE = 3
WATER_CLUSTER_MAX_SIZE = 6
FOREST_PER_HALF = 6
MOUNTAIN_PER_HALF = 6
DESERT_PER_HALF = 4

# Crystal positions (TDD B.2)
POSSIBLE_CRYSTAL_POSITIONS = [
    (-3, -1), (-3, 1),
    (-2, -2), (-2, 0), (-2, 2),
    (-1, -3), (-1, 3),
    (0, -6), (0, -4), (0, 4), (0, 6),
    (1, -3), (1, 3),
    (2, -2), (2, 0), (2, 2),
    (3, -1), (3, 1),
]

# --- Resources ---
STARTING_RESOURCES = 1_000
RESOURCE_CAP = 999_999
RESOURCE_MIN = 0

# --- Units ---
MAX_UNITS_PER_HEX = 5
UNIT_MOVEMENT_COST = 1

# Stack order: first = first to take damage
STACK_ORDER = [UnitType.VANGUARD, UnitType.STRIKER, UnitType.ARTILLERY, UnitType.SCOUT]

# --- Buildings ---
MAX_BUILDINGS_PER_HEX = 3

# --- Influence ---
TOWNHALL_INFLUENCE = 1.00
INFLUENCE_DECAY_PER_RING = 0.05
INFLUENCE_MIN = 0.00
INFLUENCE_MAX = 1.00
WATCHTOWER_INFLUENCE_MULTIPLIER = 2.0
UNIT_INFLUENCE_NORMAL = 0.20
UNIT_INFLUENCE_UNPAID = 0.10

# --- Combat ---
SUPPORT_MODIFIER = 0.25

# --- Sacrifice ---
SACRIFICE_FOOD_COST = 1_000
SACRIFICE_WOOD_COST = 1_000
SACRIFICE_CRYSTAL_COST = 1_000
SACRIFICE_FOOD_ATK_MULT = 1.5
SACRIFICE_WOOD_DEF_MULT = 2.0
SACRIFICE_CRYSTAL_VISION_MULT = 2.0

# --- Turn ---
TURN_TIME_LIMIT_SECONDS = 90
TURN_LIMIT = 100
DISCONNECT_ABANDON_SECONDS = 60
MISSED_TURNS_BEFORE_ABANDON = 3

# --- Starting ELO ---
STARTING_ELO = 1_000


# =============================================================================
# Biome properties
# =============================================================================

BUILDABLE_BIOMES: set[Biome] = {
    Biome.PLAIN, Biome.FOREST, Biome.MOUNTAIN,
    Biome.DESERT, Biome.CRYSTAL,
}

PASSABLE_BIOMES: set[Biome] = {
    Biome.PLAIN, Biome.FOREST, Biome.MOUNTAIN,
    Biome.DESERT, Biome.CRYSTAL,
    # AETHER_WELL tile_type is passable even though not a biome; handled separately
}

# Individual unit ATK modifier based on defender's biome (TDD D.7)
BIOME_COMBAT_MODIFIERS: dict[str, dict[Biome, float]] = {
    "STRIKER": {
        Biome.PLAIN: 1.5,
        Biome.FOREST: 0.5,
        Biome.MOUNTAIN: 1.0,
        Biome.DESERT: 1.0,
        Biome.CRYSTAL: 1.0,
    },
    "ARTILLERY": {
        Biome.PLAIN: 1.0,
        Biome.FOREST: 0.5,
        Biome.MOUNTAIN: 1.5,
        Biome.DESERT: 1.0,
        Biome.CRYSTAL: 1.0,
    },
    "VANGUARD": {
        Biome.PLAIN: 1.0,
        Biome.FOREST: 1.0,
        Biome.MOUNTAIN: 1.0,
        Biome.DESERT: 1.0,
        Biome.CRYSTAL: 1.0,
    },
    "SCOUT": {
        Biome.PLAIN: 1.0,
        Biome.FOREST: 1.0,
        Biome.MOUNTAIN: 1.0,
        Biome.DESERT: 1.0,
        Biome.CRYSTAL: 1.0,
    },
}


# =============================================================================
# Unit Definitions (TDD B.6)
# =============================================================================

@dataclass(frozen=True)
class UnitStats:
    """Immutable template for a unit type. Use UNIT_REGISTRY for lookups."""
    unit_type: UnitType
    hp: int
    atk: int
    def_: int
    move: int
    vision: int
    maintenance: dict[str, int]   # resource → amount per turn
    production_cost: dict[str, int]  # resource → amount
    produced_at: BuildingType

    def to_dict(self) -> dict:
        return {
            "type": self.unit_type.value,
            "hp": self.hp,
            "atk": self.atk,
            "def": self.def_,
            "move": self.move,
            "vision": self.vision,
        }


UNIT_REGISTRY: dict[UnitType, UnitStats] = {
    UnitType.STRIKER: UnitStats(
        unit_type=UnitType.STRIKER,
        hp=60, atk=35, def_=10, move=2, vision=2,
        maintenance={"food": 30},
        production_cost={"food": 50, "iron": 30, "crystal": 10},
        produced_at=BuildingType.BARRACKS,
    ),
    UnitType.VANGUARD: UnitStats(
        unit_type=UnitType.VANGUARD,
        hp=120, atk=60, def_=25, move=1, vision=2,
        maintenance={"food": 20},
        production_cost={"food": 60, "iron": 40, "crystal": 10},
        produced_at=BuildingType.GARRISON,
    ),
    UnitType.ARTILLERY: UnitStats(
        unit_type=UnitType.ARTILLERY,
        hp=50, atk=45, def_=5, move=1, vision=2,
        maintenance={"oil": 15},
        production_cost={"oil": 40, "iron": 80, "crystal": 10},
        produced_at=BuildingType.FOUNDRY,
    ),
    UnitType.SCOUT: UnitStats(
        unit_type=UnitType.SCOUT,
        hp=40, atk=10, def_=5, move=3, vision=4,
        maintenance={"food": 5},
        production_cost={"food": 30, "wood": 20, "crystal": 10},
        produced_at=BuildingType.STABLES,
    ),
}


@dataclass
class Unit:
    """Runtime unit instance on a hex."""
    unit_type: UnitType
    player: Player
    sacrifices_used: list[str] = field(default_factory=list)

    @property
    def stats(self) -> UnitStats:
        return UNIT_REGISTRY[self.unit_type]

    @property
    def hp(self) -> int:
        return self.stats.hp

    @property
    def atk(self) -> int:
        return self.stats.atk

    @property
    def def_(self) -> int:
        return self.stats.def_

    @property
    def move(self) -> int:
        return self.stats.move

    @property
    def vision(self) -> int:
        return self.stats.vision

    def to_dict(self) -> dict:
        return {
            "type": self.unit_type.value,
            "player": self.player.value,
            "hp": self.hp,
            "atk": self.atk,
            "def": self.def_,
            "move": self.move,
            "vision": self.vision,
        }


# =============================================================================
# Building Definitions (TDD B.5)
# =============================================================================

@dataclass(frozen=True)
class BuildingStats:
    """Immutable template for a building type."""
    building_type: BuildingType
    required_biome: Optional[Biome]  # None = any buildable biome
    production: Optional[dict[str, int]]  # per-turn resource production
    produces_unit: Optional[UnitType]  # for military buildings
    build_cost: dict[str, int]
    vision: int = 2
    effect: Optional[str] = None  # description


BUILDING_REGISTRY: dict[BuildingType, BuildingStats] = {
    # --- Resource Buildings ---
    BuildingType.FARM: BuildingStats(
        building_type=BuildingType.FARM,
        required_biome=Biome.PLAIN,
        production={"food": 20},
        produces_unit=None,
        build_cost={"wood": 50, "stone": 50},
    ),
    BuildingType.FORAGER_HUT: BuildingStats(
        building_type=BuildingType.FORAGER_HUT,
        required_biome=Biome.FOREST,
        production={"food": 10},
        produces_unit=None,
        build_cost={"stone": 30, "iron": 20},
    ),
    BuildingType.LUMBER_CAMP: BuildingStats(
        building_type=BuildingType.LUMBER_CAMP,
        required_biome=Biome.FOREST,
        production={"wood": 20},
        produces_unit=None,
        build_cost={"stone": 40, "iron": 20},
    ),
    BuildingType.QUARRY: BuildingStats(
        building_type=BuildingType.QUARRY,
        required_biome=Biome.MOUNTAIN,
        production={"stone": 20},
        produces_unit=None,
        build_cost={"wood": 60, "iron": 20},
    ),
    BuildingType.IRON_MINE: BuildingStats(
        building_type=BuildingType.IRON_MINE,
        required_biome=Biome.MOUNTAIN,
        production={"iron": 15},
        produces_unit=None,
        build_cost={"wood": 80, "stone": 50},
    ),
    BuildingType.OIL_RIG: BuildingStats(
        building_type=BuildingType.OIL_RIG,
        required_biome=Biome.DESERT,
        production={"oil": 10},
        produces_unit=None,
        build_cost={"iron": 100, "stone": 100},
    ),
    BuildingType.CRYSTAL_MINE: BuildingStats(
        building_type=BuildingType.CRYSTAL_MINE,
        required_biome=Biome.CRYSTAL,
        production={"crystal": 5},
        produces_unit=None,
        build_cost={"iron": 150, "stone": 150},
    ),
    # --- Military Buildings ---
    BuildingType.BARRACKS: BuildingStats(
        building_type=BuildingType.BARRACKS,
        required_biome=Biome.PLAIN,
        production=None,
        produces_unit=UnitType.STRIKER,
        build_cost={"wood": 100, "stone": 100},
    ),
    BuildingType.GARRISON: BuildingStats(
        building_type=BuildingType.GARRISON,
        required_biome=Biome.PLAIN,
        production=None,
        produces_unit=UnitType.VANGUARD,
        build_cost={"stone": 150, "iron": 50},
    ),
    BuildingType.FOUNDRY: BuildingStats(
        building_type=BuildingType.FOUNDRY,
        required_biome=Biome.PLAIN,
        production=None,
        produces_unit=UnitType.ARTILLERY,
        build_cost={"iron": 200, "oil": 100},
    ),
    BuildingType.STABLES: BuildingStats(
        building_type=BuildingType.STABLES,
        required_biome=Biome.PLAIN,
        production=None,
        produces_unit=UnitType.SCOUT,
        build_cost={"wood": 100, "food": 50},
    ),
    # --- Support Buildings ---
    BuildingType.WATCHTOWER: BuildingStats(
        building_type=BuildingType.WATCHTOWER,
        required_biome=Biome.PLAIN,
        production=None,
        produces_unit=None,
        build_cost={"stone": 200, "wood": 50},
        vision=6,
        effect="Doubles BFS-propagated influence at its tile (capped 1.00)",
    ),
    BuildingType.DECOY_FOUNDATION: BuildingStats(
        building_type=BuildingType.DECOY_FOUNDATION,
        required_biome=None,  # any except Water
        production=None,
        produces_unit=None,
        build_cost={"stone": 20, "wood": 20},
        effect="Consumes a building slot; no other effect",
    ),
    # --- Townhall (pre-placed, not buildable) ---
    BuildingType.TOWNHALL: BuildingStats(
        building_type=BuildingType.TOWNHALL,
        required_biome=Biome.PLAIN,
        production=None,
        produces_unit=None,
        build_cost={},
        vision=2,
        effect="Win condition target. Fixed 1.00 influence. Indestructible.",
    ),
}


@dataclass
class Building:
    """Runtime building instance on a hex."""
    building_type: BuildingType
    built_this_turn: bool = True  # True = cannot be used until next turn

    @property
    def stats(self) -> BuildingStats:
        return BUILDING_REGISTRY[self.building_type]

    def to_dict(self) -> dict:
        return {"type": self.building_type.value}


# =============================================================================
# Resource System (TDD B.4)
# =============================================================================

@dataclass
class Resources:
    """Player's resource pool. All values clamped to [0, RESOURCE_CAP]."""
    food: int = 0
    wood: int = 0
    stone: int = 0
    iron: int = 0
    oil: int = 0
    crystal: int = 0

    def can_afford(self, costs: dict[str, int]) -> bool:
        """Check if all costs can be paid."""
        for resource, amount in costs.items():
            if getattr(self, resource, 0) < amount:
                return False
        return True

    def add(self, income: dict[str, int]) -> Resources:
        """Return new Resources with income added (capped)."""
        result = Resources(
            food=self.food, wood=self.wood, stone=self.stone,
            iron=self.iron, oil=self.oil, crystal=self.crystal,
        )
        for resource, amount in income.items():
            current = getattr(result, resource, 0)
            setattr(result, resource, min(current + amount, RESOURCE_CAP))
        return result

    def subtract(self, costs: dict[str, int]) -> Resources:
        """Return new Resources with costs deducted (floor 0)."""
        result = Resources(
            food=self.food, wood=self.wood, stone=self.stone,
            iron=self.iron, oil=self.oil, crystal=self.crystal,
        )
        for resource, amount in costs.items():
            current = getattr(result, resource, 0)
            setattr(result, resource, max(current - amount, 0))
        return result

    def is_zero(self) -> bool:
        """True if ALL resources are at 0 (triggers halved unit influence)."""
        return all(
            getattr(self, r) == 0
            for r in ["food", "wood", "stone", "iron", "oil", "crystal"]
        )

    def to_dict(self) -> dict:
        return {
            "food": self.food, "wood": self.wood, "stone": self.stone,
            "iron": self.iron, "oil": self.oil, "crystal": self.crystal,
        }

    @classmethod
    def starting(cls) -> Resources:
        """New player's starting resources (1000 each)."""
        return cls(
            food=STARTING_RESOURCES, wood=STARTING_RESOURCES,
            stone=STARTING_RESOURCES, iron=STARTING_RESOURCES,
            oil=STARTING_RESOURCES, crystal=STARTING_RESOURCES,
        )

    @classmethod
    def from_dict(cls, d: dict) -> Resources:
        return cls(
            food=d.get("food", 0), wood=d.get("wood", 0),
            stone=d.get("stone", 0), iron=d.get("iron", 0),
            oil=d.get("oil", 0), crystal=d.get("crystal", 0),
        )


# =============================================================================
# Hex Class (Double Coordinates)
# =============================================================================

@dataclass
class Hex:
    """
    Hex tile using double coordinates (x, y).

    Immutable: x, y, biome, tile_type
    Mutable: ownership, influence, buildings, units, visible, last_known_*
    """
    x: int
    y: int
    biome: Biome = Biome.PLAIN
    tile_type: TileType = TileType.NORMAL
    ownership: Player = Player.NEUTRAL
    influence: float = 0.0
    buildings: list[Optional[Building]] = field(default_factory=lambda: [None, None, None])
    units: list[Unit] = field(default_factory=list)
    visible: bool = False
    last_known_buildings: Optional[list] = None
    last_known_units: Optional[list] = None

    @property
    def coord(self) -> tuple[int, int]:
        return (self.x, self.y)

    @property
    def is_passable(self) -> bool:
        """Can units enter this hex?"""
        if self.biome == Biome.WATER:
            return False
        return True

    @property
    def is_buildable(self) -> bool:
        """Can buildings be placed on this hex?"""
        if self.tile_type in (TileType.AETHER_WELL, TileType.TOWNHALL):
            return False
        if self.biome not in BUILDABLE_BIOMES:
            return False
        return True

    @property
    def building_count(self) -> int:
        return sum(1 for b in self.buildings if b is not None)

    @property
    def unit_count(self) -> int:
        return len(self.units)

    @property
    def is_full(self) -> bool:
        """Hex at max unit capacity?"""
        return len(self.units) >= MAX_UNITS_PER_HEX

    @property
    def is_contested(self) -> bool:
        """Does this hex have units from both players?"""
        players = {u.player for u in self.units}
        return len(players) > 1

    def get_units_by_player(self, player: Player) -> list[Unit]:
        return [u for u in self.units if u.player == player]

    def has_enemy_units(self, player: Player) -> bool:
        return any(u.player != player for u in self.units)

    def has_watchtower(self) -> bool:
        return any(
            b is not None and b.building_type == BuildingType.WATCHTOWER
            for b in self.buildings
        )

    def has_building_of_type(self, bt: BuildingType) -> bool:
        return any(
            b is not None and b.building_type == bt
            for b in self.buildings
        )

    def add_unit(self, unit: Unit):
        """Add unit in correct stack position (TDD B.6)."""
        if len(self.units) >= MAX_UNITS_PER_HEX:
            raise ValueError(f"Hex at ({self.x},{self.y}) is at max unit capacity")
        # Insert in stack order
        try:
            target_idx = STACK_ORDER.index(unit.unit_type)
        except ValueError:
            self.units.append(unit)
            return
        for i, existing in enumerate(self.units):
            try:
                existing_idx = STACK_ORDER.index(existing.unit_type)
            except ValueError:
                continue
            if target_idx < existing_idx:
                self.units.insert(i, unit)
                return
        self.units.append(unit)

    def remove_unit(self, unit: Unit) -> bool:
        """Remove a specific unit instance. Returns True if found."""
        try:
            self.units.remove(unit)
            return True
        except ValueError:
            return False

    def get_first_damage_unit(self) -> Optional[Unit]:
        """First unit in stack order to take damage."""
        if not self.units:
            return None
        return self.units[0]

    def sort_units_by_stack_order(self):
        """Re-sort existing units by STACK_ORDER (used after combat casualties)."""
        def sort_key(u: Unit):
            try:
                return STACK_ORDER.index(u.unit_type)
            except ValueError:
                return 99
        self.units.sort(key=sort_key)

    def clamp_influence(self):
        """Clamp influence to [0.0, 1.0]."""
        if self.influence < INFLUENCE_MIN:
            self.influence = INFLUENCE_MIN
        elif self.influence > INFLUENCE_MAX:
            self.influence = INFLUENCE_MAX

    def to_dict(self) -> dict:
        """Full serialization for the hex."""
        return {
            "x": self.x,
            "y": self.y,
            "biome": self.biome.value,
            "tile_type": self.tile_type.value,
            "ownership": self.ownership.value,
            "influence": round(self.influence, 2),
            "buildings": [
                b.to_dict() if b is not None else None
                for b in self.buildings
            ],
            "units": [u.to_dict() for u in self.units],
            "visible": self.visible,
            "last_known_buildings": self.last_known_buildings,
            "last_known_units": self.last_known_units,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Hex:
        """Deserialize from dict. Unit/Building references must be resolved separately."""
        h = cls(
            x=d["x"],
            y=d["y"],
            biome=Biome(d["biome"]),
            tile_type=TileType(d.get("tile_type", "NORMAL")),
            ownership=Player(d.get("ownership", "NEUTRAL")),
            influence=float(d.get("influence", 0.0)),
        )
        # Buildings
        blds = []
        for b in d.get("buildings", [None, None, None]):
            if b is None:
                blds.append(None)
            else:
                blds.append(Building(building_type=BuildingType(b["type"])))
        h.buildings = blds
        # Units
        units = []
        for u in d.get("units", []):
            units.append(Unit(
                unit_type=UnitType(u["type"]),
                player=Player(u["player"]),
            ))
        h.units = units
        h.visible = d.get("visible", False)
        h.last_known_buildings = d.get("last_known_buildings")
        h.last_known_units = d.get("last_known_units")
        return h

    def __hash__(self) -> int:
        return hash((self.x, self.y))

    def __repr__(self) -> str:
        return (
            f"Hex({self.x},{self.y} biome={self.biome.value} "
            f"owner={self.ownership.value} inf={self.influence:.2f} "
            f"units={self.unit_count} blds={self.building_count})"
        )


# =============================================================================
# Combat Result
# =============================================================================

@dataclass
class CombatResult:
    """Result of combat resolution on a single hex."""
    hex_coord: tuple[int, int]
    attacker_won: bool
    tie: bool = False
    hex_captured: bool = False
    attacker_survivors: list[Unit] = field(default_factory=list)
    defender_survivors: list[Unit] = field(default_factory=list)
    total_atk: float = 0.0
    total_def: float = 0.0
    outcome: float = 0.0

    def to_dict(self) -> dict:
        return {
            "hex": list(self.hex_coord),
            "attacker_won": self.attacker_won,
            "tie": self.tie,
            "hex_captured": self.hex_captured,
            "attacker_survivors": len(self.attacker_survivors),
            "defender_survivors": len(self.defender_survivors),
            "total_atk": round(self.total_atk, 2),
            "total_def": round(self.total_def, 2),
            "outcome": round(self.outcome, 2),
        }


# =============================================================================
# Game Action
# =============================================================================

@dataclass
class GameAction:
    """A single player action (pending or resolved)."""
    action_type: ActionType
    player: Player
    data: dict
    turn: int = 0

    def to_dict(self) -> dict:
        return {
            "action_type": self.action_type.value,
            "player": self.player.value,
            "data": self.data,
            "turn": self.turn,
        }


# =============================================================================
# Matchmaking entry
# =============================================================================

@dataclass
class MatchmakingEntry:
    player_id: int
    elo_rating: int
    joined_at: float  # time.time()
