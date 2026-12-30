.PHONY: preflight up down logs test status clean help

PYTHON ?= python3

help:
	@echo "======================================================================"
	@echo "   🛰️ SMART MONEY & TRADER RADAR // COMMANDER CONTROL INTERFACE"
	@echo "======================================================================"
	@echo "  make preflight  - Run async pre-flight node & storage diagnostic suite"
	@echo "  make up         - Build and start production Docker container cluster"
	@echo "  make down       - Stop and remove container cluster"
	@echo "  make logs       - Tail live container execution logs"
	@echo "  make test       - Execute full test suite and Chaos Stress Simulator"
	@echo "  make status     - Query live radar metrics via Commander CLI"
	@echo "  make clean      - Clean temporary test artifacts"
	@echo "======================================================================"

preflight:
	$(PYTHON) scripts/preflight_check.py

up:
	docker-compose up -d --build

down:
	docker-compose down

logs:
	docker-compose logs -f --tail=100

test:
	$(PYTHON) tests/chaos_simulator.py

status:
	$(PYTHON) radar_ctl.py status

clean:
	rm -rf __pycache__ src/**/__pycache__ tests/__pycache__ .pytest_cache
	rm -f /tmp/crucible_test.db*
