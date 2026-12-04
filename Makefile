.PHONY: test demo-up demo-reset

test:
	pytest -v tests/test_contracts.py tests/test_firestore_schema.py tests/test_gateway_health.py

demo-up:
	python scripts/demo.py up

demo-reset:
	python scripts/demo.py reset
