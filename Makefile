.PHONY: run rund services stop clean gen load schema kafka-schema setup teardown streamer-start streamer-stop lint test check
.DEFAULT_GOAL = run

COMPOSE = docker compose --env-file .env.local

# Runs all services in detached mode.
run:
	$(COMPOSE) up -d --build --wait --wait-timeout 300

# Runs all services without detached mode (for debugging).
rund:
	$(COMPOSE) up --build

# Shows all service statuses.
services:
	$(COMPOSE) ps

# Stops all running services.
stop:
	$(COMPOSE) down

# Cleans up all resources including volumes.
clean:
	$(COMPOSE) down -v

gen:
	./scripts/gen.sh

load:
	./scripts/load.sh

schema:
	./scripts/schema.sh

kafka-schema:
	./scripts/kafka-schema.sh

setup:
	./scripts/setup.sh

teardown:
	./scripts/teardown.sh

streamer-start:
	$(COMPOSE) --profile streamer up -d --build energosbyt_streamer

streamer-stop:
	$(COMPOSE) --profile streamer stop energosbyt_streamer

lint:
	poetry run ruff check .
	poetry run ruff format --check .
	poetry run mypy app scripts tests

test:
	poetry run pytest

check: lint test
