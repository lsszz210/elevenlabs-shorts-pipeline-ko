PYTHON ?= python3
PYTHONPATH_SRC = PYTHONPATH=src

.PHONY: validate scan test dryrun demo clean

validate:
	$(PYTHONPATH_SRC) $(PYTHON) -m shorts_pipeline validate --script examples/script.sample.json --config examples/pipeline.sample.toml

scan:
	$(PYTHON) scripts/scan_secrets.py .

test:
	$(PYTHONPATH_SRC) $(PYTHON) -m unittest discover -s tests -v

dryrun:
	$(PYTHONPATH_SRC) $(PYTHON) -m shorts_pipeline run --script examples/script.sample.json --config examples/pipeline.sample.toml --out out/dryrun --mode mock --dry-run

demo:
	$(PYTHON) scripts/make_demo_assets.py
	$(PYTHONPATH_SRC) $(PYTHON) -m shorts_pipeline run --script examples/script.full.sample.json --config examples/pipeline.sample.toml --out out/demo --mode mock

clean:
	rm -rf out __pycache__ */__pycache__ src/*/__pycache__ *.egg-info
