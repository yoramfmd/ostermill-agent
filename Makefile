PYTHON ?= python3

.PHONY: test check demo fixtures eval-offline eval-live

test:
	$(PYTHON) -m unittest discover -s tests -v

check: test
	$(PYTHON) scripts/check_project.py

fixtures:
	$(PYTHON) scripts/build_fixtures.py

demo:
	$(PYTHON) -m ostermill run --case C01 --provider offline

eval-offline:
	$(PYTHON) -m ostermill eval --provider offline --repeats 1 --output .runtime/offline-$$(date +%Y%m%d-%H%M%S)

eval-live:
	$(PYTHON) -m ostermill eval --provider codex --models gpt-6.1-sol gpt-6-luna --repeats 10 --output .runtime/live-$$(date +%Y%m%d-%H%M%S)
