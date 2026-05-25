# Backend Infrastructure Audit

> Generated: 2026-05-25 | Updated: 2026-05-25 (Phase 1 complete) | EvoToolAgent V3.0

## Current Status Summary

| Layer | Status | Default | Production-ready? |
|-------|--------|---------|-------------------|
| SQLite | **Active** | `sqlite+aiosqlite:///./data/evotoolagent.db` | Dev only |
| PostgreSQL | **Config ready, untested** | `postgresql+asyncpg://...` (commented out) | Code is ready |
| Redis (session) | **Code complete, disabled** | `redis://localhost:6379/0`, `USE_REDIS_SESSION=false` | Code is ready |
| Docker | **Files exist, untested** | `Dockerfile` + `docker-compose.yml` | Config ready |
| Health check | **Phase 1 complete** | `GET /health` → DB + Redis probes | Adequate |
| DB seed/init | **Phase 1 complete** | `AUTO_SEED_ON_STARTUP=false`, explicit via `scripts/init_backend.py` | Safe |
| Trace persistence | **SQLAlchemy async** | Trace + TraceStep in DB | PostgreSQL-compatible |
| Session persistence | **Memory (volatile)** | `MemorySessionStore` | Lost on restart |
| Alembic migrations | **None** | N/A | Not present |

---

## Phase 1 Completed (2026-05-25)

- [x] `AUTO_SEED_ON_STARTUP=false` — app startup creates tables only, never seeds
- [x] `scripts/init_backend.py` — explicit init with `--reset` / `--seed-if-empty`
- [x] `.dockerignore` — excludes `.venv`, `__pycache__`, `.git`, `reports`, etc.
- [x] `GET /health` — DB ping, Redis ping (if enabled), session backend, RAG gate status
- [x] `scripts/check_backend_infra.py` — infra diagnostic, exits non-zero on failure
- [x] Connection pool config — `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_RECYCLE` (PostgreSQL only)
- [x] `docker-compose.yml` — added usage comments and seed command docs
- [x] `.env.example` — added `AUTO_SEED_ON_STARTUP` and pool config

---

## 1. Existing Implemented Pieces

### 1.1 Database Layer (`app/storage/`)

- **Config**: `DATABASE_URL` in [config.py](app/core/config.py#L19) defaults to SQLite; PostgreSQL URL documented in [.env.example](.env.example#L10)
- **Engine**: `create_async_engine(settings.DATABASE_URL)` in [database.py](app/storage/database.py#L6) — generic SQLAlchemy async, database-agnostic
- **Models** ([models.py](app/storage/models.py)): 10 tables — User, Passenger, Aircraft, Seat, FlightSeat, Flight, Order, Refund, Trace, TraceStep. All use standard SQLAlchemy Column types (String, Integer, Float, Boolean, DateTime, Text, JSON). No raw SQL, no database-specific constructs.
- **JSON columns**: `TraceStep.tool_args` and `TraceStep.tool_result` use `Column(JSON)` — compatible with both SQLite (stored as TEXT) and PostgreSQL (native JSONB).
- **Auto-create**: `init_db()` calls `Base.metadata.create_all` in [database.py](app/storage/database.py#L21-L24), triggered by FastAPI `lifespan` in [main.py](app/main.py#L14-L20).
- **Seed**: `seed_database()` in [seed.py](app/storage/seed.py#L304) uses generic SQLAlchemy inserts — no database-specific code.
- **Dependencies**: `asyncpg>=0.29.0` and `redis>=5.0.0` are both in [requirements.txt](requirements.txt#L5-L6).

### 1.2 Session/State Layer (`app/session/`)

- **Abstract interface**: `SessionStore` ABC in [base.py](app/session/base.py) — `get()`, `set()`, `delete()`
- **Memory store** ([memory_store.py](app/session/memory_store.py)): In-process dict, deep-copies on get/set
- **Redis store** ([redis_store.py](app/session/redis_store.py)): Full implementation using `redis.asyncio`, lazy connection via `_ensure_client()`, key prefix `session:`, JSON serialization
- **Factory** ([factory.py](app/session/factory.py)): `get_session_store()` returns `RedisSessionStore` when `USE_REDIS_SESSION=true`, falls back to `MemorySessionStore` on Redis connection failure (unless `APP_ENV=docker`)
- **Config**: `REDIS_URL` and `USE_REDIS_SESSION` defined in [config.py](app/core/config.py#L21-L22)

### 1.3 Docker Layer

- **Dockerfile** ([Dockerfile](Dockerfile)): Python 3.12-slim, installs `gcc libpq-dev` (needed for asyncpg), copies app, exposes 8000, runs `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- **docker-compose.yml** ([docker-compose.yml](docker-compose.yml)): 3 services — `backend` (builds from Dockerfile), `postgres` (16-alpine with healthcheck), `redis` (7-alpine). Backend depends on postgres `service_healthy` + redis `service_started`. Volume mounts `./data:/app/data`. Named volume `pgdata` for PostgreSQL persistence.
- **.env.example** ([.env.example](.env.example)): Documents both SQLite (default) and Docker PostgreSQL URL, both local and Docker Redis URLs

### 1.4 Trace System (`app/agent/trace.py`, `app/api/traces.py`)

- **TraceManager**: Writes Trace + TraceStep via SQLAlchemy async, uses independent DB session
- **API**: `GET /traces/{trace_id}` returns full trace with steps via `selectinload(Trace.steps)`
- Fully PostgreSQL-compatible (standard SQLAlchemy, no raw SQL)

### 1.5 Health Endpoint

- `GET /health` in [main.py](app/main.py#L51-L53) returns `{"status": "ok"}`
- No dependency checks (DB, Redis)

---

## 2. Half-Implemented Pieces

### 2.1 PostgreSQL Wiring

- Config URL documented but commented out in `.env.example`
- `asyncpg` installed but never tested against the seed data
- `seed_database()` uses generic SQLAlchemy — should work, but JSON columns may behave differently (SQLite TEXT vs PostgreSQL JSONB)
- No connection pool tuning (pool_size, max_overflow, pool_recycle)

### 2.2 Redis Session Store

- Full code exists and compiles
- Factory supports toggle via `USE_REDIS_SESSION`
- Not enabled in current `.env` — no `USE_REDIS_SESSION` or `REDIS_URL` entries
- `pending_action` is embedded in session scratchpad (the dict stored by SessionStore), so it WILL survive restarts with Redis — but currently does NOT with MemoryStore
- No TTL/expiry on Redis keys (sessions live forever)

### 2.3 Docker Compose

- Files exist but have never been run
- Backend depends on `postgres: service_healthy` — correct
- Backend `env_file: .env` — the `.env` must be edited to uncomment Docker URLs before `docker compose up`
- No `.dockerignore` — will copy entire repo including `__pycache__`, `.venv`, `data/`, `reports/`
- DB initialization strategy: relies on `lifespan` → `init_db()` + `seed_database()`. This means the backend container seeds on EVERY restart, which resets data. Need a startup script or conditional seeding.
- Named volume `pgdata` for postgres — data persists across restarts, but backend re-seeds on each start

### 2.4 Health Checks

- Endpoint exists but only returns static `{"status": "ok"}`
- No DB ping, no Redis ping

---

## 3. Missing Pieces

| Item | Details |
|------|---------|
| `.dockerignore` | Not present — Docker build context includes `.venv`, `__pycache__`, etc. |
| Alembic migrations | No migration framework — relies on `create_all` for schema |
| DB init script | `scripts/init_backend.py` does not exist — no Docker startup script |
| Connection pool config | No `pool_size`, `max_overflow`, `pool_recycle` settings |
| Redis TTL | Session keys have no expiry |
| Health probes | `/health` doesn't check DB or Redis connectivity |
| Infra check script | No `scripts/check_backend.py` or similar |
| Production `.env` template | `.env.example` has Docker URLs but no pool config or production defaults |

---

## 4. Risk Assessment

### Safe Changes (will not break /chat)

| Change | Risk | Rationale |
|--------|------|-----------|
| Add `.dockerignore` | None | Build-only, no runtime impact |
| Add Alembic (empty initial) | None | Migration framework, doesn't change runtime |
| Add health probes (DB/Redis ping) | Very low | Read-only check, new endpoint or extend existing |
| Add `pool_size`/`pool_recycle` config | Very low | Only affects connection pooling |
| Add Redis TTL config | Very low | Only affects session expiry |
| Enable `USE_REDIS_SESSION=true` with Redis running | Low | Factory handles fallback gracefully |
| Create `scripts/check_backend.py` | None | Read-only diagnostic script |

### Risky Changes (require testing)

| Change | Risk | Rationale |
|--------|------|-----------|
| Switch `DATABASE_URL` to PostgreSQL | Medium | JSON columns, seed data, connection string — need full eval run |
| Conditional seed on startup | Medium | Must not break eval harness which relies on re-seeding |
| Remove `seed_database()` from lifespan | Medium | Eval harness calls `seed_database()` independently, but `/chat` startup flow may break |
| Add connection pool recycling | Low | Standard config, but need to test with idle connections |

### Do Not Change List

These must remain untouched:
- Business tools (`app/tools/`)
- Pending confirmation semantics (`app/agent/pending_manager.py`)
- RAG gate logic (`app/routing/rag_gate.py`)
- Eval cases (`data/eval/`)
- `/chat` route logic (`app/agent/airline_runtime.py` dispatch)
- `normalize_user_input()` / `route_intent()` behavior
- `resolve_order_reference()` priority chain

---

## 5. Recommended Completion Plan

### Phase 1: PostgreSQL Config + Seed Verification

1. Add `DATABASE_URL` pool parameters to `Settings`:
   - `DB_POOL_SIZE: int = 5`
   - `DB_MAX_OVERFLOW: int = 10`
   - `DB_POOL_RECYCLE: int = 3600`
2. Update `create_async_engine()` in [database.py](app/storage/database.py) to use pool config
3. Create `scripts/check_db.py` — connects, runs `SELECT 1`, reports version
4. Test seed with PostgreSQL: `DATABASE_URL=postgresql+asyncpg://... python scripts/seed_db.py --reset`
5. Run full eval suite against PostgreSQL

### Phase 2: Redis Session Store

1. Add `USE_REDIS_SESSION=true` and `REDIS_URL` to `.env.example` Docker section
2. Add optional TTL config: `SESSION_TTL_SECONDS: int = 86400`
3. Update `RedisSessionStore.set()` to use `ex=` parameter
4. Create `scripts/check_redis.py` — connects, sets/gets/deletes a test key
5. Verify pending_action survives restart with Redis

### Phase 3: Docker Compose Productionization

1. Add `.dockerignore` (exclude `__pycache__`, `.venv`, `.git`, `reports/`, `archive/`)
2. Create `scripts/docker_entrypoint.sh` — runs `init_db()` then starts uvicorn (no seed)
3. Update Dockerfile to use entrypoint script
4. Add `APP_ENV=docker` to Docker `.env` section
5. Update `docker-compose.yml` backend healthcheck
6. Test: `docker compose up`, verify `/health`, `/chat`, `/traces/{id}`

### Phase 4: Health Endpoint + Infra Check

1. Extend `/health` to return:
   ```json
   {
     "status": "ok",
     "db": "connected",
     "db_type": "postgresql",
     "redis": "connected",
     "session_backend": "redis"
   }
   ```
2. Create `scripts/check_backend.py` — comprehensive infra diagnostic (DB, Redis, disk, config)

---

## 6. Files Inspected

| File | Purpose |
|------|---------|
| `app/core/config.py` | Settings — DATABASE_URL, REDIS_URL, USE_REDIS_SESSION |
| `app/storage/database.py` | Async engine, session factory, init_db, close_db |
| `app/storage/models.py` | 10 ORM models (User..TraceStep) |
| `app/storage/seed.py` | Seed states, reset_database, seed_database |
| `app/session/base.py` | SessionStore ABC |
| `app/session/memory_store.py` | In-memory session store |
| `app/session/redis_store.py` | Redis session store (full implementation) |
| `app/session/factory.py` | get_session_store() with Redis fallback |
| `app/agent/trace.py` | TraceManager — writes Trace + TraceStep |
| `app/api/traces.py` | GET /traces/{trace_id} endpoint |
| `app/api/chat.py` | POST /chat endpoint |
| `app/main.py` | FastAPI app, lifespan, /health, route registration |
| `Dockerfile` | Python 3.12-slim, uvicorn |
| `docker-compose.yml` | backend + postgres + redis services |
| `.env` | Current active config |
| `.env.example` | Documented config with Docker comments |
| `requirements.txt` | Dependencies (asyncpg, redis both present) |
| `scripts/seed_db.py` | Full seed script with --reset |
| `app/memory/mem0_adapter.py` | Mem0 memory (separate from session store) |
