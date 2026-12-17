# Aether Hex

Backend for **Aether Hex**, a two-player turn-based strategy game played on a flat-top hexagonal grid. Players control Red and Blue factions, build structures, produce units, expand territory through influence, and fight for control of the central Aether Well and the enemy Townhall.

The project is a **Python FastAPI** service backed by **PostgreSQL**, with a pure-Python game engine and a deterministic, seed-based map generator.

---

## Features

- **Authentication** — user signup and login with bcrypt password hashing and JWT bearer tokens.
- **Player profiles** — profile fields for ELO rating, wins, losses, abandons, and support tier.
- **Matchmaking** — FIFO queue that pairs waiting players and creates a game with a random seed.
- **Deterministic map generation** — a 179-tile "pill" map generated from a 6-digit seed, with special tiles, crystal deposits, water clusters, and terrain biomes.
- **Game engine** — pure-Python engine (no FastAPI or SQLAlchemy dependencies) implementing:
  - Six resources with a 1,000 starting stock and 999,999 cap.
  - 14 building types (resource, military, support, and pre-placed Townhall) with biome and cost requirements.
  - Four unit types (Striker, Vanguard, Artillery, Scout) with stacking order and production.
  - Move, build, produce, sacrifice, undo, end-turn, surrender, and emoji actions.
  - Turn processing: resource income, queued unit spawning, maintenance, and BFS influence propagation.
  - Simultaneous combat resolution on contested hexes with biome modifiers, influence multipliers, adjacent support, and proportional casualties.
  - Win conditions: enemy Townhall capture or the turn limit.
  - Fog-of-war vision filtering and last-known-state snapshots.
- **Persistence** — games, action history, turn snapshots, and the matchmaking queue are stored in PostgreSQL. Active game state is serialized to JSONB.
- **Database migrations** — Alembic migration chain with autogenerate support.
- **Manual test client** — a browser-based API client served at `/static/test_client.html`.

---

## Technology Stack

| Area | Technology |
|------|------------|
| Language | Python 3.10+ |
| Web framework | FastAPI |
| Validation | Pydantic v2 / pydantic-settings |
| Database | PostgreSQL |
| ORM | SQLAlchemy 2.x |
| Migrations | Alembic |
| Authentication | python-jose (JWT), passlib (bcrypt) |
| Testing | pytest, httpx |

---

## Project Structure

```text
AetherHex/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI application entry point
│   │   ├── api/
│   │   │   ├── auth.py              # /auth routes (signup, login, me)
│   │   │   ├── game.py              # /game routes (matchmaking, state, actions)
│   │   │   └── profile.py           # /profile routes
│   │   ├── core/
│   │   │   ├── auth.py              # get_current_user dependency
│   │   │   ├── config.py            # Settings loaded from environment
│   │   │   └── security.py          # JWT and bcrypt helpers
│   │   ├── db/
│   │   │   ├── base.py              # SQLAlchemy DeclarativeBase
│   │   │   └── session.py           # Engine, SessionLocal, get_db()
│   │   ├── models/
│   │   │   ├── base.py              # TimestampMixin
│   │   │   ├── user.py              # User model
│   │   │   └── game.py              # Game, GameAction, MoveHistory, MatchmakingEntry
│   │   ├── schemas/
│   │   │   └── schemas.py           # Pydantic request/response schemas
│   │   └── services/
│   │       ├── auth_service.py      # Registration and authentication logic
│   │       ├── game_repository.py   # Game and matchmaking persistence
│   │       └── engine/              # Pure game logic (stdlib only)
│   │           ├── constants.py     # Enums, tunable values, Hex, Unit, Building, Resources
│   │           ├── hexagon.py       # Double-coordinate hex math
│   │           ├── map_generation.py# Seeded deterministic map generation
│   │           ├── influence.py     # BFS influence propagation
│   │           ├── state.py         # GameState, PlayerState, vision/FoW
│   │           ├── rules.py         # Validation, combat, economy, turn processing
│   │           └── engine.py        # GameEngine orchestrator and matchmaking
│   ├── alembic/                     # Alembic environment and migrations
│   ├── static/
│   │   └── test_client.html         # Browser-based manual API client
│   ├── tests/                       # Automated tests
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── requirements.txt
│   └── .env.example
├── docs/
│   └── TDD.md                       # Game design specification
├── .gitignore
└── README.md
```

---

## Prerequisites

- Python 3.10 or newer
- PostgreSQL with a database and user for the application
- `pip` and `venv` (or another virtual environment tool)

---

## Setup

### 1. Clone and create a virtual environment

```bash
cd backend
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the example file and edit it with your local values:

```bash
cp .env.example .env
```

| Variable | Description | Example |
|----------|-------------|---------|
| `ENV` | Environment name | `development` |
| `DATABASE_URL` | SQLAlchemy PostgreSQL connection string | `postgresql+psycopg2://user:password@localhost:5432/aether_hex` |
| `SECRET_KEY` | Secret used to sign JWT tokens | `change-me-to-a-long-random-string` |
| `ALGORITHM` | JWT signing algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime in minutes | `60` |
| `PYTHONPATH` | Python import path | `.` |

The `.env` file is gitignored; only `.env.example` should be committed. Use a long random value for `SECRET_KEY` outside local development.

### 4. Prepare PostgreSQL

Create a database and user matching your `DATABASE_URL`, for example:

```sql
CREATE USER user WITH PASSWORD 'password';
CREATE DATABASE aether_hex OWNER user;
```

### 5. Run migrations

From the `backend/` directory (with your virtual environment active and `.env` configured):

```bash
alembic upgrade head
```

Other migration commands:

```bash
alembic revision --autogenerate -m "description"   # create a new migration
alembic downgrade -1                                # roll back one migration
alembic history                                     # show migration history
```

`alembic/env.py` reads the database URL from `DATABASE_URL` via the application settings.

---

## Running Locally

From `backend/` with the virtual environment active:

```bash
uvicorn app.main:app --reload
```

The server starts at `http://localhost:8000`.

- Health check: `GET http://localhost:8000/`
- Interactive API docs (Swagger UI): `http://localhost:8000/docs`
- Alternative API docs: `http://localhost:8000/redoc`
- Manual API test client: `http://localhost:8000/static/test_client.html`

---

## API Overview

### Authentication

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/signup` | No | Create a user (`username`, `email`, `password`) |
| POST | `/auth/login` | No | Log in with `email` and `password`; returns a JWT |
| GET | `/auth/me` | Yes | Return the authenticated user |

### Profiles

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/profile/me` | Yes | Authenticated user's profile |
| GET | `/profile/{user_id}` | No | Public profile for a user |

### Games

All game endpoints require `Authorization: Bearer <token>`.

| Method | Path | Description |
|--------|------|-------------|
| POST | `/game/queue` | Join the matchmaking queue; pairs the first two waiting players |
| POST | `/game/queue/cancel` | Leave the matchmaking queue |
| GET | `/game/active` | Get the active game for the current user |
| GET | `/game/{game_id}` | Get the vision-filtered game state |
| POST | `/game/{game_id}/action` | Submit an action (`{ "action_type": "...", "data": { ... } }`) |
| POST | `/game/{game_id}/undo` | Undo the last pending action and refund its cost |
| POST | `/game/{game_id}/end-turn` | End the turn, resolve combat, and advance to the opponent |
| POST | `/game/{game_id}/surrender` | Forfeit the game |
| GET | `/game/{game_id}/history?since_turn=N` | Action history for a participant |
| POST | `/game/{game_id}/pause` | Request a pause (placeholder response) |
| POST | `/game/{game_id}/pause/respond` | Accept or refuse a pause (placeholder response) |
| POST | `/game/{game_id}/emoji` | Send an emoji reaction |

### Supported Action Payloads

`POST /game/{game_id}/action` takes `action_type` and a `data` object. Coordinates are `[x, y]` pairs in the double-coordinate system.

| `action_type` | `data` fields |
|---------------|---------------|
| `MOVE` | `from`, `to`, `unit_type` |
| `BUILD` | `building_type`, `coord` |
| `PRODUCE` | `building_type`, `unit_type`, `coord` |
| `SACRIFICE` | `unit_type`, `sacrifice_type` (`FOOD`, `WOOD`, `CRYSTAL`), `coord` |
| `END_TURN` | `{}` (also available via `/game/{game_id}/end-turn`) |
| `SURRENDER` | `{}` (also available via `/game/{game_id}/surrender`) |
| `EMOJI` | `emoji` |

Building types: `FARM`, `FORAGER_HUT`, `LUMBER_CAMP`, `QUARRY`, `IRON_MINE`, `OIL_RIG`, `CRYSTAL_MINE`, `BARRACKS`, `GARRISON`, `FOUNDRY`, `STABLES`, `WATCHTOWER`, `DECOY_FOUNDATION` (and the pre-placed `TOWNHALL`).

Unit types: `STRIKER`, `VANGUARD`, `ARTILLERY`, `SCOUT`.

---

## Game Design

The authoritative game rules, formulas, building costs, unit stats, and tunable constants are documented in [`docs/TDD.md`](docs/TDD.md).

---

## Running Tests

From `backend/` with the virtual environment active:

```bash
pytest
```

The test suite covers map generation determinism, hex math, game creation and influence, build/undo actions, move validation, sacrifice validation, fog-of-war filtering, JWT and password helpers, and API health/static routes. The tests do not require a running PostgreSQL instance.

---

## Current Scope and Limitations

- Active games are held in an in-memory engine registry, so the service is designed for a single application process. Game state is persisted to PostgreSQL at turn boundaries and on surrender.
- Matchmaking pairs players in FIFO order; ELO rating is stored on user profiles but matchmaking does not yet use an ELO threshold or update ratings after games.
- Pause endpoints, turn timers, WebSockets, and bot AI are not implemented.
- This repository contains the backend only; the frontend is not included.

---

## License

No license file is included in this repository.
