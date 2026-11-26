.PHONY: db dev-backend dev-frontend dev-worker test lint api demo reset

db:            ## Entwicklungsdatenbank starten
	docker compose up -d --wait

dev-backend: db  ## API mit Auto-Reload auf :8000 (startet die Datenbank bei Bedarf mit)
	cd backend && uv run --no-active alembic upgrade head && uv run --no-active uvicorn thanato.main:create_app --factory --reload

dev-worker: db  ## Versand-Worker (im Fake-Modus wird nichts wirklich verschickt)
	cd backend && uv run --no-active thanato worker --intervall 5

dev-frontend:  ## Vite-Dev-Server auf :5173 (leitet /api an :8000 weiter)
	cd frontend && npm run dev

demo:          ## Demo-Mandant mit erfundenen Daten anlegen
	cd backend && uv run --no-active thanato demo-anlegen

reset: db      ## Entwicklungsdatenbank leeren und mit Demodaten neu aufsetzen
	cd backend && uv run --no-active alembic downgrade base && uv run --no-active alembic upgrade head
	cd backend && uv run --no-active thanato demo-anlegen

test: db
	cd backend && uv run --no-active pytest
	cd frontend && npm test

lint:
	cd backend && uv run --no-active ruff check . && uv run --no-active ruff format --check . && uv run --no-active mypy src tests
	cd frontend && npm run lint && npm run typecheck

api:           ## OpenAPI-Schema exportieren und TypeScript-Client neu generieren
	cd backend && uv run --no-active thanato openapi ../frontend/openapi.json
	cd frontend && npm run gen:api
