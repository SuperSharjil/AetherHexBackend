import pytest

from app.services.engine.constants import (
    ActionType,
    Biome,
    BuildingType,
    Player,
    SacrificeType,
    TileType,
    Unit,
    UnitType,
)
from app.services.engine.engine import GameEngine
from app.services.engine.hexagon import (
    generate_map_coordinates,
    hex_distance,
    hex_neighbors,
)
from app.services.engine.map_generation import MapGenerator
from app.services.engine.rules import validate_move, validate_sacrifice


def test_map_generation_is_deterministic():
    first = MapGenerator(seed=123456).generate()
    second = MapGenerator(seed=123456).generate()

    assert set(first) == set(second)
    assert len(first) == len(generate_map_coordinates()) == 179
    for coord in first:
        assert first[coord].biome == second[coord].biome
        assert first[coord].tile_type == second[coord].tile_type
        assert first[coord].ownership == second[coord].ownership


def test_map_places_special_tiles():
    hex_map = MapGenerator(seed=123456).generate()

    assert hex_map[(0, 0)].tile_type == TileType.AETHER_WELL
    red_townhall = hex_map[(0, 12)]
    assert red_townhall.tile_type == TileType.TOWNHALL
    assert red_townhall.ownership == Player.RED
    blue_townhall = hex_map[(0, -12)]
    assert blue_townhall.tile_type == TileType.TOWNHALL
    assert blue_townhall.ownership == Player.BLUE


def test_hex_geometry():
    assert hex_distance(0, 0, 0, 2) == 1
    assert hex_distance(0, 0, 0, 12) == 6
    assert hex_distance(0, 0, 1, 1) == 1
    assert len(hex_neighbors(0, 0)) == 6


def test_create_game_initial_state():
    engine = GameEngine()
    state = engine.create_game(1, 2, seed=123456)

    assert len(state.hexes) == 179
    assert state.active_player == Player.RED
    assert state.turn == 1
    assert state.players[Player.RED].resources.food == 1000
    assert state.hexes[(0, 12)].has_building_of_type(BuildingType.TOWNHALL)
    assert state.hexes[(0, -12)].has_building_of_type(BuildingType.TOWNHALL)
    assert state.hexes[(0, 12)].influence == pytest.approx(1.0)
    assert state.hexes[(0, 10)].influence == pytest.approx(0.95)


def test_build_and_undo_round_trip():
    engine = GameEngine()
    state = engine.create_game(1, 2, seed=123456)

    accepted, error, _ = engine.submit_action(
        state.game_id,
        1,
        ActionType.BUILD,
        {"building_type": "FARM", "coord": [0, 10]},
    )
    assert accepted, error
    assert state.players[Player.RED].resources.wood == 950
    assert state.players[Player.RED].resources.stone == 950
    assert state.hexes[(0, 10)].has_building_of_type(BuildingType.FARM)

    accepted, error, _ = engine.undo_action(state.game_id, 1)
    assert accepted, error
    assert state.players[Player.RED].resources.wood == 1000
    assert state.players[Player.RED].resources.stone == 1000
    assert not state.hexes[(0, 10)].has_building_of_type(BuildingType.FARM)


def test_move_validation_rules():
    engine = GameEngine()
    state = engine.create_game(1, 2, seed=123456)
    source = state.hexes[(0, 12)]
    unit = Unit(unit_type=UnitType.STRIKER, player=Player.RED)
    source.add_unit(unit)

    ok, _ = validate_move(unit, (0, 12), (0, 10), state)
    assert ok

    state.hexes[(0, 18)].biome = Biome.PLAIN
    ok, error = validate_move(unit, (0, 12), (0, 18), state)
    assert not ok
    assert "move range" in error

    ok, error = validate_move(unit, (0, 12), (0, 12), state)
    assert not ok
    assert "different hex" in error


def test_sacrifice_validation_and_fog_of_war():
    engine = GameEngine()
    state = engine.create_game(1, 2, seed=123456)
    well = state.hexes[(0, 0)]
    unit = Unit(unit_type=UnitType.STRIKER, player=Player.RED)
    well.add_unit(unit)

    ok, error = validate_sacrifice(
        unit, SacrificeType.CRYSTAL, (0, 0), Player.RED, state
    )
    assert ok, error

    view = state.get_visible_state(Player.RED)
    assert view["hexes"]["0,12"]["visible"] is True
    assert view["hexes"]["0,-12"]["visible"] is False
    assert view["hexes"]["0,-12"]["biome"] == "UNKNOWN"
