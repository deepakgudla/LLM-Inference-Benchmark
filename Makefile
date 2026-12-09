.PHONY: install test lint exporter bench monitoring-up monitoring-down

install:
	pip install -r requirements.lock
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check .
	ruff format --check .

exporter:
	qwen-exporter

bench:
	qwen-bench --output-dir results

monitoring-up:
	docker compose -f docker/docker-compose.yml up -d

monitoring-down:
	docker compose -f docker/docker-compose.yml down
