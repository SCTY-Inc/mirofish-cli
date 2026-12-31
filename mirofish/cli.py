"""Command line. Results go to stdout, progress to stderr."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import webbrowser

from . import engine, files, render, sim, store
from .llm import LLM, parse_providers


def say(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mirofish", description="See what happens after what happens next.")
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")

    def add(name: str, text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=text, description=text)
        p.add_argument("--json", action="store_true", help="print the full record as JSON")
        return p

    play = add("play", "Play a move forward three orders and back from what you want")
    play.add_argument("move", help="the decision or action being considered")
    play.add_argument("--want", required=True, help="the future you want, and for whom. Never invented for you")
    play.add_argument("--horizon", default="3 years")
    play.add_argument("--option", action="append", default=[], metavar="TEXT", help="another option to test (repeatable)")
    play.add_argument("--file", action="append", default=[], metavar="PATH", help="pdf, md or txt evidence (repeatable)")
    play.add_argument("--offline", action="store_true", help="skip web research; the move is not sent to a search engine")
    play.add_argument("--baseline", action="store_true", help="also ask one plain prompt, to see if this earned its keep")
    play.add_argument("--models", default=os.environ.get("MIROFISH_MODELS", "claude:sonnet"), help="e.g. claude:sonnet,codex")

    play.add_argument("--rounds", type=int, default=4, help="rounds the players act out; 0 skips the rehearsal (default 4, max 8)")

    inject = add("inject", "Rewind a rehearsal, drop an event in, and let the players carry on")
    inject.add_argument("run")
    inject.add_argument("event")
    inject.add_argument("--round", type=int, default=2, help="round in which it happens (default 2)")

    ask = add("ask", "Question a player about what they lived through")
    ask.add_argument("run")
    ask.add_argument("player", help="player id, part of a name, or 'all'")
    ask.add_argument("question")

    replay = add("replay", "Follow the rehearsal round by round")
    replay.add_argument("run", nargs="?", default="last")
    replay.add_argument("--open", action="store_true", help="open the interactive replay in a browser")

    fork = add("fork", "Replay a run with one thing changed")
    fork.add_argument("run")
    fork.add_argument("what_if")
    for p in (play, fork, inject):
        p.add_argument("--background", action="store_true", help="return the run id now; read it later with show")

    add("watch", "Check the web for a run's early warning signs").add_argument("run")
    add("show", "Print a run's brief, or its progress").add_argument("run", nargs="?", default="last")
    add("list", "List recent runs")
    add("doctor", "Check that everything needed is installed").add_argument(
        "--models", default=os.environ.get("MIROFISH_MODELS", "claude:sonnet")
    )
    work = sub.add_parser("_work")
    work.add_argument("run")
    work.set_defaults(json=False)
    return parser


def start(run: dict, args: argparse.Namespace) -> int:
    say(f"run {run['id']}")
    if args.background:
        with open(store.run_dir(run["id"]) / "log.txt", "w") as log:
            subprocess.Popen(
                [sys.executable, "-m", "mirofish", "_work", run["id"]],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
            )
        summary = {"id": run["id"], "status": "running", "next": f"mirofish show {run['id']}"}
        print(json.dumps(summary) if args.json else run["id"])
        return 0
    return finish(work(run), args.json)


def work(run: dict) -> dict:
    engine.execute(run, LLM(parse_providers(run["models"])), say)
    folder = store.run_dir(run["id"])
    store.write(folder / "brief.md", render.brief(run))
    if run.get("sim"):
        store.write(folder / "replay.html", render.replay_page(run))
    if run.get("baseline"):
        store.write(folder / "baseline.md", run["baseline"])
    say(f"saved {folder / 'brief.md'}")
    return run


def finish(run: dict, as_json: bool) -> int:
    print(json.dumps(run, indent=2, ensure_ascii=False) if as_json else render.brief(run))
    return 1 if run["status"] == "failed" else 0


def dispatch(args: argparse.Namespace) -> int:
    if args.command == "play":
        for name in ("move", "want"):
            if not getattr(args, name).strip():
                raise ValueError(f"{name} is empty")
        if not 0 <= args.rounds <= sim.MAX_ROUNDS:
            raise ValueError(f"rounds must be 0 to {sim.MAX_ROUNDS}")
        parse_providers(args.models)
        files.read_all(args.file)
        texts = [("move", args.move), *(("you", o) for o in args.option), ("default", "Do nothing new and wait")]
        options = [{"from": who, "text": text, "id": f"O{n}"} for n, (who, text) in enumerate(texts, 1)]
        return start(
            store.create(
                args.move, want=args.want, horizon=args.horizon, options=options, offline=args.offline,
                files=[os.path.abspath(f) for f in args.file], models=args.models, want_baseline=args.baseline, rounds=args.rounds,
            ),
            args,
        )
    if args.command == "fork":
        if not args.what_if.strip():
            raise ValueError("what_if is empty")
        return start(engine.fork(store.load(args.run), args.what_if), args)
    if args.command == "inject":
        if not args.event.strip():
            raise ValueError("event is empty")
        return start(engine.inject(store.load(args.run), args.event, args.round), args)
    if args.command == "ask":
        if not args.question.strip():
            raise ValueError("question is empty")
        run = store.load(args.run)
        found = sim.ask(run, args.player, args.question, LLM(parse_providers(run["models"])))
        run["asked"] = run.get("asked", []) + found
        store.save(run)
        print(json.dumps(found, indent=2, ensure_ascii=False) if args.json else render.answers(found))
        return 0
    if args.command == "replay":
        return replay(store.load(args.run), args)
    if args.command == "_work":
        work(store.load(args.run))
        return 0
    if args.command == "watch":
        run = store.load(args.run)
        entry = engine.watch(run, LLM(parse_providers(run["models"])))
        store.write(store.run_dir(run["id"]) / "brief.md", render.brief(run))
        print(json.dumps(entry, indent=2, ensure_ascii=False) if args.json else render.signs(entry))
        return 0
    if args.command == "show":
        return finish(store.load(args.run), args.json)
    if args.command == "list":
        rows = [{k: r[k] for k in ("id", "status", "stage", "created", "move")} for r in store.recent()]
        print(json.dumps(rows, indent=2, ensure_ascii=False) if args.json else "\n".join(f"{r['id']}  {r['status']}  {r['move'][:70]}" for r in rows))
        return 0
    return doctor(args)


def replay(run: dict, args: argparse.Namespace) -> int:
    if not run.get("sim"):
        raise ValueError(f"{run['id']} has no rehearsal")
    print(json.dumps(run["sim"], indent=2, ensure_ascii=False) if args.json else render.timeline(run))
    page = store.run_dir(run["id"]) / "replay.html"
    if page.exists():
        say(f"interactive replay: {page}")
        if args.open:
            webbrowser.open(page.as_uri())
    return 0


def doctor(args: argparse.Namespace) -> int:
    needed = {p.name for p in parse_providers(args.models)} | {"claude"}  # web research always uses claude
    checks = {f"{name} installed": shutil.which(name) is not None for name in sorted(needed)}
    folder = store.home()
    folder.mkdir(parents=True, exist_ok=True)
    checks[f"can write to {folder}"] = os.access(folder, os.W_OK)
    if args.json:
        print(json.dumps(checks, indent=2))
    else:
        print("\n".join(f"{'ok  ' if ok else 'FAIL'}  {name}" for name, ok in checks.items()))
    return 0 if all(checks.values()) else 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return dispatch(args)
    except (ValueError, OSError) as exc:
        code, error = 2, str(exc)
    except RuntimeError as exc:
        code, error = 1, str(exc)
    except KeyboardInterrupt:
        code, error = 130, "stopped"
    if args.json:
        print(json.dumps({"error": error}))
    say(f"error: {error}")
    return code
