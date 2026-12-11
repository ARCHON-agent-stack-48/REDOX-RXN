PYTHON ?= python3.10
PYTEST ?= $(PYTHON) -m pytest

.PHONY: test demo verify clean

test:
	$(PYTEST) -q

demo:
	PYTHONPATH=src $(PYTHON) -m redox demo

verify:
	@test -n "$(RUN)" || (echo "usage: make verify RUN=runs/<id>" && exit 1)
	PYTHONPATH=src $(PYTHON) -m redox verify --run "$(RUN)"

clean:
	rm -rf runs runtime .pytest_cache
	find src tests -name '__pycache__' -type d -prune -exec rm -rf {} +
