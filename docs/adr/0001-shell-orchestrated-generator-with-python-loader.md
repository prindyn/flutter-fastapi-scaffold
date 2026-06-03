# Generator stays shell-orchestrated with a Python config loader

The scaffold generator (`setup.sh`) parses `scaffold.config.yaml` and renders the Flutter + FastAPI templates. We are replacing the brittle inline AWK extraction with a Python **config loader** (`scripts/load_config.py`, using PyYAML) that parses, validates against the auth provider registry, and emits shell-sourceable `KEY=value` lines — but `setup.sh` **remains the orchestrator**. We deliberately did **not** rewrite the whole generator in Python.

Why record this: a future reader will see Python being invoked from the shell and reasonably ask "why not just write the generator in Python?" The answer is a real trade-off. `setup.sh` is the user-facing entry point and stays a thin, readable, dependency-light orchestrator; the loader is pure, data-driven mechanism behind it. The generator is build-time tooling, never shipped into the generated app, and must stay driven entirely by `scaffold.config.yaml` (hardcoding no providers or features) — see the genericity invariant in `CONTEXT.md`.

## Considered options

- **Validation pass only** — keep AWK, add a Python pre-flight. Rejected: leaves the brittle AWK in place.
- **Python loader emits sourceable vars** (chosen) — removes AWK, shell stays orchestrator.
- **Full Python generator** — rewrite parse+substitute in Python. Rejected for now: largest change, weakens the shell-first entry point. Revisit via a new ADR if the loader approach proves insufficient.
