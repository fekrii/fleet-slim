include .env
export

.PHONY: up down reset ps logs psql migrate seed seed-small bench lint test

up:            ## start the stack and wait for healthchecks
	docker compose up -d --wait 
	docker compose run --rm minio-init    # one-shot: creates buckets, then exits

down:          ## stop containers, keep data
	docker compose down

reset:         ## stop and DELETE all data volumes
	docker compose down -v

ps:
	docker compose ps

logs:
	docker compose logs -f --tail=100

psql:          ## interactive psql into the OLTP database
	docker compose exec postgres psql -U $(PG_USER) -d $(PG_DB)

migrate:       ## apply db/migrations/*.sql in order (idempotent: CREATE IF NOT EXISTS)
	for f in db/migrations/*.sql; do \
	  echo "applying $$f"; \
	  docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U $(PG_USER) -d $(PG_DB) < $$f || exit 1; \
	done

seed:          ## 12 months of history, 1.5M+ telemetry rows (takes a few minutes)
	uv run python -m simulator generate --days 365 --telemetry-days 30

seed-small:    ## 7 days, for quick iteration while you develop the simulator
	uv run python -m simulator generate --days 7 --telemetry-days 2

bench:         ## run the 15 business questions with timings
	for f in db/questions/*.sql; do \
	  echo "== $$f"; \
	  docker compose exec -T postgres psql -U $(PG_USER) -d $(PG_DB) -c '\timing on' -f - < $$f; \
	done

lint:
	uv run ruff check . && uv run ruff format --check .

test:
	uv run pytest -q
