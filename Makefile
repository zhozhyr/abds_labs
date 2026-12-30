.PHONY: run rund services stop clean gen load schema kafka-schema setup teardown streamer-start streamer-stop airflow-wait demo-orphan demo-fix lint test check
.DEFAULT_GOAL = run

COMPOSE = docker compose --env-file .env.local
export AIRFLOW_UID ?= $(shell id -u)

# Runs all services in detached mode.
run: | .env
	mkdir -p volume/airflow/logs
	$(COMPOSE) up -d --build --wait --wait-timeout 300

# Runs all services without detached mode (for debugging).
rund: | .env
	mkdir -p volume/airflow/logs
	$(COMPOSE) up --build

# автогрейдер ищет настройки в .env, здесь нужна ссылка на .env.local
.env:
	ln -s .env.local .env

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

airflow-wait:
	@for i in $$(seq 1 60); do \
		if $(COMPOSE) exec -T energosbyt_airflow python /opt/airflow/healthcheck.py >/dev/null 2>&1; then \
			exit 0; \
		fi; \
		sleep 5; \
	done; \
	exit 1

demo-orphan:
	bash scripts/demo-payment.sh orphan

demo-fix:
	bash scripts/demo-payment.sh fix

lint:
	poetry run ruff check .
	poetry run ruff format --check .
	poetry run mypy app scripts tests

test:
	poetry run pytest

check: lint test
