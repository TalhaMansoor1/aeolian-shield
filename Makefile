.PHONY: test demo serve coverage compile benchmark docker-build docker-up

PYTHON ?= python3
PORT ?= 8000

test:
	$(PYTHON) -m unittest discover -s tests -v

demo:
	$(PYTHON) -m aeolian_shield demo

serve:
	$(PYTHON) -m aeolian_shield serve --seed --port $(PORT)

compile:
	$(PYTHON) -m compileall -q aeolian_shield tests

# Line coverage using only the standard library (trace module).
# Excludes tests/ and __main__ entry points; see README for the method.
coverage:
	$(PYTHON) run_tests.py --coverage

docker-build:
	docker build -t aeolian-shield:latest .

docker-up:
	docker compose up --build

benchmark:
	$(PYTHON) benchmarks/benchmark.py
