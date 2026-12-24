export PATH := $(CURDIR)/.venv/bin:$(PATH)
PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
lint:
	black --check src tests examples
	isort --check-only src tests examples
	flake8 src tests examples
test:
	$(PYTHON) -m pytest -q
ci: lint test
demo:
	$(PYTHON) examples/run.py
	$(PYTHON) examples/clients.py
ci-docker:
	docker run --rm -v "$(CURDIR):/src:ro" python:3.13 sh -ec 'mkdir /work; cd /work; cp -r /src/src /src/tests /src/examples /src/pyproject.toml /src/README.md /src/Makefile /src/.flake8 .; pip install . pytest pytest-socket black isort flake8 pep8-naming; make ci'

UNDERSTUDY ?= $(if $(wildcard ../understudy/pyproject.toml),../understudy,understudy==0.5.0)
SIM = uv run --isolated --python 3.13 --frozen --with $(UNDERSTUDY) python
.PHONY: patience
patience:
	$(SIM) -m pytest -q examples/check_patience.py
	$(SIM) examples/patience.py

.PHONY: dialogues check-sources
dialogues:
	$(SIM) -m pytest -q examples/check_dialogues.py
	$(SIM) examples/dialogues.py

check-sources:
	$(PYTHON) examples/check_clients.py
	Rscript --vanilla examples/check_sources.R
	uv run --isolated --python 3.13 --frozen --with ../wikifuse --with internetarchive --with httpx python -m pytest -q examples/check_sources.py

SPHINX = uv run --isolated --frozen --python 3.13 --group docs sphinx-build -W
.PHONY: docs
docs:
	$(SPHINX) -b html docs _site
	$(SPHINX) -b doctest docs _doctest
