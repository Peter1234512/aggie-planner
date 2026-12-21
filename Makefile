.PHONY: setup run check benchmark reset demo
PY = .venv/bin/python
export NEXT_TELEMETRY_DISABLED := 1

setup:
	python3 -m venv .venv
	$(PY) -m pip install -r requirements.txt
	npm --prefix web ci --cache "$(CURDIR)/.npm-cache" --no-audit --no-fund

run:
	@$(PY) -m uvicorn backend.api:app --host 127.0.0.1 --port 8000 & api=$$!; \
	trap 'kill "$$api" 2>/dev/null || true' EXIT; \
	npm --prefix web run dev

check:
	$(PY) -m unittest discover -v
	npm --prefix web run check
	npm --prefix web run build

benchmark:
	$(PY) benchmark.py

reset demo:
	@$(PY) -c 'from backend.api import Reset, bootstrap, reset; reset(Reset(revision=bootstrap("demo" if "$@"=="demo" else "personal")["revision"], demo="$@"=="demo")); print("$@ complete. Open /?workspace=demo for the demo or / for the personal draft.")'
