# Impact Radar (FastAPI)

Python/FastAPI port of the Spring Boot backend. `db/` and `frontend/` are copied unchanged from the
Java repo (branch `feature/diff-aware-severity`), so the API contract and schema stay identical.

## Run

```bash
docker compose up -d --build          # UI on :8000, API on :8081, Postgres on :15433
```

Ports are offset from the Java stack (80 / 8080 / 15432) so both can run side by side.

## Develop

```bash
uv sync
docker compose up -d postgres
cp .env.example .env                  # then set the port to 15433
uv run uvicorn app.main:app --reload --port 8081
uv run pytest                         # DB-backed tests skip if Postgres isn't reachable
```

## Parity against the Java backend

```bash
python scripts/parity.py --java http://localhost:8080 --py http://localhost:8081
python scripts/parity.py --mutate     # also writes identical versions to BOTH databases
```

## Status

- [x] M0 skeleton, compose, health routes
- [x] M1 `GET /api/files`, `/{id}/graph`, `/{id}/impact`
- [x] M2 `POST /files/{id}/versions`, `GET /files/{id}/versions`, `GET /versions/{id}/change`: line diff, severity scorer, reach x severity impact
- [x] M3 chunking, embeddings, semantic search, candidates, review (accept / reject / undo); also the discovery-only scoring code (`CorpusProfile`, `TfIdfModel`, `EmpiricalDistribution`, `DocumentMentions`)
- [x] M4 Ollama generation, `ai_generations`, MCP at `/mcp`
- [x] M5 `eval/` scripts against both backends
