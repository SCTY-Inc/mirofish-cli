"""The rehearsal: players act in rounds, each knowing only what has reached them.

Everyone moves at once and in private. A referee then decides what really came of
it and who finds out. Code, not the models, enforces who can see what.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from . import prompts, schema
from .llm import LLM, LLMError

MAX_ROUNDS = 8
EVERYONE = "everyone"
QUIET = {"kind": "wait", "what": "Does nothing visible.", "tell": [], "why": "", "remember": ""}


def cast(run: dict, llm: LLM) -> dict:
    found = llm.ask(prompts.cast(run), schema.Cast).model_dump()
    players = [{"id": f"P{n}", **p} for n, p in enumerate(found["players"], 1)]
    if len(players) < 3:
        raise LLMError("fewer than three players; nothing to rehearse")
    movers = [p for p in players if p["is_mover"]] or players[:1]
    for p in players:
        p["is_mover"] = p is movers[0]
    calendar = (found["calendar"] + [f"Round {n}" for n in range(1, MAX_ROUNDS + 1)][len(found["calendar"]):])[: run["rounds"]]
    return {"players": players, "calendar": calendar}


def play(run: dict, llm: LLM, pool: ThreadPoolExecutor, say: Callable[[str], None], save: Callable[[], None]) -> dict:
    """Play the remaining rounds. A run made by `inject` arrives with its early rounds already played."""
    sim = run.setdefault("sim", {"opening": opening(run), "rounds": []})
    for number in range(len(sim["rounds"]) + 1, run["rounds"] + 1):
        sim["rounds"].append(play_round(run, sim, number, llm, pool, say))
        save()
    sim["story"] = llm.ask(prompts.story(run), schema.Story).model_dump()
    if sim["story"]["turning_point_event"] not in event_ids(sim):
        sim["story"]["turning_point_event"] = ""
    return {"sim": sim}


def opening(run: dict) -> dict:
    knows = [p["id"] for p in run["players"] if p["is_mover"] or p["hears_at_start"]]
    return {"id": "X0.1", "what": f"The move is made: {run['move']}", "causes": [], "seen_by": knows}


def play_round(run: dict, sim: dict, number: int, llm: LLM, pool: ThreadPoolExecutor, say: Callable[[str], None]) -> dict:
    when = run["calendar"][number - 1]
    say(f"  -- {when} --")
    injected = [
        {"id": f"X{number}.i{n}", "what": i["what"], "causes": [], "seen_by": [EVERYONE], "injected": True}
        for n, i in enumerate((i for i in run.get("injected", []) if i["round"] == number), 1)
    ]
    for event in injected:
        say(f"  !! {event['what']}")
    current = {"number": number, "when": when, "moves": [], "events": injected}
    active = still_in(run["players"], sim)
    # A player keeps the same model all the way through, so mixed models really are different minds.
    jobs = {
        p["id"]: pool.submit(llm.ask, prompts.turn(run, p, view(p["id"], sim, current), when), schema.Turn, turn=int(p["id"][1:]) - 1)
        for p in active
    }
    names = {p["id"]: p["name"] for p in run["players"]}
    failed = 0
    for pid, job in jobs.items():
        try:
            move = job.result().model_dump()
        except LLMError:
            failed += 1
            move = {**QUIET, "failed": True}
        move["tell"] = known(move["tell"], names)
        current["moves"].append({"id": f"M{number}.{pid}", "player": pid, **move})
        if move["kind"] != "wait":
            say(f"  {names[pid]}: {move['what']}")
    if failed * 2 > len(jobs):
        raise LLMError(f"{failed} of {len(jobs)} players did not answer in round {number}")
    if failed:
        run["notes"].append(f"Round {number}: {failed} players did not answer and were treated as doing nothing.")
    outcome = llm.ask(prompts.referee(run, sim, current), schema.Outcome).model_dump()
    events, dropped = settle_events(outcome["events"], number, event_ids(sim) | {e["id"] for e in injected}, current["moves"], names)
    if dropped:
        run["notes"].append(f"Round {number}: dropped {dropped} events that nothing had caused.")
    for event in events:
        say(f"  => {event['what']}")
    return {**current, "events": injected + events, "world": outcome["world"]}


def known(ids: list[str], names: dict[str, str]) -> list[str]:
    if EVERYONE in ids:
        return [EVERYONE]
    return [i for i in dict.fromkeys(ids) if i in names]


def settle_events(events: list[dict], number: int, earlier: set[str], moves: list[dict], names: dict) -> tuple[list[dict], int]:
    """Keep only events with a real cause: something a player did, or something that already happened."""
    allowed = earlier | {m["id"] for m in moves}
    kept = []
    for event in events:
        causes = [c for c in dict.fromkeys(event["causes"]) if c in allowed]
        if causes:
            kept.append({"id": f"X{number}.{len(kept) + 1}", "what": event["what"], "causes": causes, "seen_by": known(event["seen_by"], names)})
    return kept, len(events) - len(kept)


def event_ids(sim: dict) -> set[str]:
    return {sim["opening"]["id"]} | {e["id"] for r in sim["rounds"] for e in r["events"]}


def still_in(players: list[dict], sim: dict) -> list[dict]:
    gone = {m["player"] for r in sim["rounds"] for m in r["moves"] if m["kind"] == "leave"}
    return [p for p in players if p["id"] not in gone]


def view(pid: str, sim: dict, current: dict | None = None) -> dict:
    """Everything one player knows: their own moves and notes, and events that reached them. Nothing else."""
    rounds = sim["rounds"] + ([current] if current else [])
    reached = lambda e: EVERYONE in e["seen_by"] or pid in e["seen_by"]
    history = [{"when": "at the start", "reached you": [sim["opening"]["what"]]}] if reached(sim["opening"]) else []
    for r in rounds:
        entry: dict = {"when": r["when"]}
        for m in r["moves"]:
            if m["player"] == pid:
                entry |= {"you did": m["what"], "your reason": m["why"], "your note to self": m["remember"]}
        heard = [e["what"] for e in r["events"] if reached(e)]
        if heard:
            entry["reached you"] = heard
        if len(entry) > 1:
            history.append(entry)
    return {"history": history}


def rewind(sim: dict, before: int) -> dict:
    return {"opening": sim["opening"], "rounds": [r for r in sim["rounds"] if r["number"] < before]}


def find(players: list[dict], who: str) -> list[dict]:
    if who.lower() == "all":
        return players
    exact = [p for p in players if p["id"].lower() == who.lower()]
    matches = exact or [p for p in players if who.lower() in p["name"].lower()]
    if len(matches) != 1:
        listing = "; ".join(f"{p['id']} {p['name']}" for p in players)
        raise ValueError(f"{who!r} matches {len(matches)} players. Choose one: {listing}")
    return matches


def ask(run: dict, who: str, question: str, llm: LLM) -> list[dict]:
    if not run.get("sim") or run["status"] != "done":
        raise ValueError(f"{run['id']} has no finished rehearsal to ask about")
    people = find(run["players"], who)
    with ThreadPoolExecutor(8) as pool:
        jobs = [
            pool.submit(llm.ask, prompts.interview(run, p, view(p["id"], run["sim"]), question), schema.Answer, turn=int(p["id"][1:]) - 1)
            for p in people
        ]
        return [{"player": p["id"], "name": p["name"], "question": question, **j.result().model_dump()} for p, j in zip(people, jobs, strict=True)]
