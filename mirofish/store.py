"""Runs on disk. One JSON file is the record; the brief is rendered from it."""

from __future__ import annotations

import json
import os
import re
import secrets
from datetime import date, datetime
from pathlib import Path

RUN_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def home() -> Path:
    return Path(os.environ.get("MIROFISH_HOME", Path.home() / ".mirofish")) / "runs"


def run_dir(run_id: str) -> Path:
    if not RUN_ID.match(run_id):
        raise ValueError(f"not a run id: {run_id!r}")
    return home() / run_id


def create(move: str, **fields) -> dict:
    slug = "-".join(re.findall(r"[a-z0-9]+", move.lower())[:5])[:40].strip("-") or "run"
    run = {
        "id": f"{date.today():%Y%m%d}-{slug}-{secrets.token_hex(2)}",
        "status": "queued",
        "stage": "queued",
        "created": datetime.now().isoformat(timespec="seconds"),
        "move": move,
        **fields,
    }
    save(run)
    return run


def save(run: dict) -> None:
    folder = run_dir(run["id"])
    folder.mkdir(parents=True, exist_ok=True)
    write(folder / "run.json", json.dumps(run, indent=2, ensure_ascii=False))


def write(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def load(ref: str) -> dict:
    """Load by full id, unique prefix, or 'last'."""
    ids = [p.parent.name for p in home().glob("*/run.json")]
    if ref == "last":
        matches = [r["id"] for r in recent(1)]
    else:
        matches = [i for i in ids if i == ref] or [i for i in ids if i.startswith(ref)]
    if not matches:
        raise FileNotFoundError(f"no run matches {ref!r}")
    if len(matches) > 1:
        raise ValueError(f"{ref!r} matches {len(matches)} runs: {', '.join(matches[:5])}")
    return _read(matches[0])


def _read(run_id: str) -> dict:
    run = json.loads((home() / run_id / "run.json").read_text(encoding="utf-8"))
    if run["status"] == "running" and not _alive(run.get("pid")):
        run["status"], run["error"] = "failed", f"stopped during {run['stage']}"
    return run


def recent(limit: int = 20) -> list[dict]:
    runs = [_read(p.parent.name) for p in home().glob("*/run.json")]
    return sorted(runs, key=lambda r: r["created"], reverse=True)[:limit]


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True
