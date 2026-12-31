PYTHON ?= python3
PYTHONPATH := src
QT_ENV := QT_QPA_PLATFORM=offscreen QSG_RHI_BACKEND=software

.PHONY: test lint check screenshots bundle clean

test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$(PYTHONPATH) $(QT_ENV) \
		$(PYTHON) -m unittest discover -s tests -v

lint:
	ruff check .
	$(PYTHON) -m compileall -q src tests tools
	bash -n native/build-bridge.sh packaging/linux/*.sh
	@if command -v shellcheck >/dev/null 2>&1; then shellcheck native/build-bridge.sh packaging/linux/*.sh; else echo "shellcheck not installed; skipped"; fi

check: test lint

screenshots:
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$(PYTHONPATH) $(QT_ENV) \
		$(PYTHON) tools/capture_screenshots.py

bundle:
	./packaging/linux/pack.sh

clean:
	rm -rf build dist *.egg-info .ruff_cache .pytest_cache voxpop-bundle.tar.gz
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find . -type f -name '*.pyc' -delete
