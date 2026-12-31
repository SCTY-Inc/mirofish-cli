# CLAUDE.md

MiroFish: rehearse a decision. Players act it out, then forward three orders, back from a wanted future, stress-test, watch. See README.md.

```bash
uv sync
uv run pytest -q && uv run ruff check .
uv run mirofish doctor
```

## Layout

```
mirofish/
  cli.py       commands; stdout = result, stderr = progress
  engine.py    the stages, and the rules that keep them honest
  sim.py       the rehearsal: cast, rounds, who knows what, inject, ask
  prompts.py   the method in words
  schema.py    what models must return
  llm.py       isolated claude/codex calls
  store.py     runs on disk
  files.py     read documents, verify quotes
  render.py    run -> brief.md, timeline, replay.html (template beside it)
skills/mirofish/  how agents should use it
```

## Rules

- **The goal is never invented.** `--want` is required.
- **Code grades confidence.** `tidy`, `check_web`, `check_files` and `settle` decide what counts. Never ask a model how sure it is.
- **Lenses work alone.** Only the merged ring is shared with the next. The rehearsal joins as one more separate voice, so `raised_by` shows what it alone found.
- **Code decides who knows what.** `sim.view` is the only source of a player's knowledge. Never pass a player the whole run, or another player's reasons or secret.
- **Do not list a player's options to them** (`can_do`). Naming an option makes a model far more likely to pick it.
- **Players are roles, not named individuals,** and are always labelled simulated.
- **No probabilities** in prompts or output.
- **Every model call stays isolated** (`llm.py`). Without the flags, the caller's CLAUDE.md, AGENTS.md and memory leak into the analysis. `codex --ignore-user-config` is not enough; it needs the bare `CODEX_HOME`.
- **File contents never reach a call with web access.**
- Schemas: every field required, no extras. OpenAI rejects anything looser.
- Tests use no mocks. They cover the pure rules; check prompt changes with a real run.
