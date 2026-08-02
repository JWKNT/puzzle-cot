# FILE PURPOSE
#
# This file provides memorable, automation-friendly entry points for the local
# development contract. `make ci` combines the offline unit/integration suite
# with validation of the shipped smoke dataset; `make demo` executes the same
# public pipeline a researcher will use, but against deterministic fixture
# responses. PYTHONPATH keeps these commands usable before package installation.
#
# Targets must remain noninteractive and credential-free unless explicitly
# named otherwise. A future release gate may extend `ci`, but should never make
# the default test path issue billable model calls or mutate authored datasets.

.PHONY: ci test validate demo

ci: test validate

test:
	PYTHONPATH=src python3 -m unittest discover -s tests -v

validate:
	PYTHONPATH=src python3 -m puzzle_cot.cli validate --dataset examples/dataset

demo:
	PYTHONPATH=src python3 -m puzzle_cot.cli pipeline --dataset examples/dataset --config examples/config.fixture.json --output runs/demo
