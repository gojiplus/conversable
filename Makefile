export PATH := $(CURDIR)/.venv/bin:$(PATH)
PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
lint:
	black --check converse tests examples
	isort --check-only converse tests examples
	flake8 converse tests examples
test:
	$(PYTHON) -m pytest -q
ci: lint test
demo:
	$(PYTHON) examples/run.py
	$(PYTHON) examples/clients.py
ci-docker:
	docker run --rm -v "$(CURDIR):/src:ro" python:3.11 sh -ec 'mkdir /work; cd /work; cp -r /src/converse /src/tests /src/examples /src/pyproject.toml /src/README.md /src/Makefile /src/.flake8 .; pip install . pytest pytest-socket black isort flake8; make ci'

UNDERSTUDY ?= $(if $(wildcard ../understudy/pyproject.toml),../understudy,understudy==0.5.0)
SIM = uv run --isolated --python 3.12 --frozen --with $(UNDERSTUDY) python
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
	uv run --isolated --python 3.12 --frozen --with ../wikifuse --with internetarchive --with httpx python -m pytest -q examples/check_sources.py
