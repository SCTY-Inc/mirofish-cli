"""The method: ground, play forward, work back, meet, stress-test, brief."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import files, prompts, schema, sim, store
from .llm import LLM, LLMError, clean_url

KEEP = {1: 6, 2: 7, 3: 6}
MIN_LENSES = 4
THIN_EVIDENCE = 4
WORKERS = 8
SIM = "rehearsal"

Say = Callable[[str], None]


def execute(run: dict, llm: LLM, say: Say) -> dict:
    """Run every stage, saving after each so a slow or broken run can be inspected."""
    started = time.monotonic()
    run.update(status="running", pid=os.getpid(), notes=run.get("notes", []))

    def stage(name: str, work: Callable[[], dict]) -> None:
        run["stage"] = name
        store.save(run)
        say(name)
        run.update(work())
        store.save(run)

    try:
        with ThreadPoolExecutor(WORKERS) as pool:
            if not run.get("evidence_done"):
                stage("gathering evidence", lambda: ground(run, llm, pool))
            if not run.get("players"):
                stage("casting the players", lambda: sim.cast(run, llm))
            if not run.get("back"):
                pending = pool.submit(llm.ask, prompts.back(run), schema.PathBack, turn=1)
            if not run.get("effects"):
                run["effects"] = []
                stage("playing first-order effects", lambda: play_ring(run, 1, llm, pool))
            if run["rounds"]:
                stage("rehearsing", lambda: sim.play(run, llm, pool, say, lambda: store.save(run)))
            for ring, label in ((2, "second"), (3, "third")):
                stage(f"playing {label}-order effects", lambda ring=ring: play_ring(run, ring, llm, pool))
            if not run.get("back"):
                stage("working back from what you want", lambda: {"back": with_ids(dump(pending.result()), "steps", "S")})
            stage("comparing the two", lambda: compare(run, llm, pool))
            stage("stress-testing the options", lambda: {"stress": stress(run, llm, pool)})
            stage("writing the brief", lambda: finish(run, llm, pool))
        run.update(status="done", stage="done")
    except Exception as exc:
        run.update(status="failed", error=f"{run['stage']}: {exc}")
        raise
    finally:
        run["cost"] = {"calls": llm.calls, "output_tokens": llm.output_tokens, "seconds": round(time.monotonic() - started)}
        store.save(run)
    return run


def dump(value) -> dict:
    return value.model_dump()


def with_ids(value: dict, key: str, prefix: str) -> dict:
    value[key] = [{"id": f"{prefix}{n}", **item} for n, item in enumerate(value[key], 1)]
    return value


def ground(run: dict, llm: LLM, pool: ThreadPoolExecutor) -> dict:
    docs = files.read_all(run["files"])
    web = None if run["offline"] else pool.submit(llm.search, prompts.research(run, date.today().isoformat()), schema.Scan)
    local = pool.submit(llm.ask, prompts.read_files(run, docs), schema.Scan) if docs else None
    evidence, unknowns, notes = [], [], run["notes"]
    if local:
        scan = dump(local.result())
        kept, dropped = check_files(scan["evidence"], docs)
        evidence += kept
        unknowns += scan["unknowns"]
        if dropped:
            notes.append(f"Dropped {dropped} file quotes that do not appear in the files.")
    if web:
        reply = web.result()
        scan = dump(reply.value)
        kept, dropped = check_web(scan["evidence"], reply.urls)
        evidence += kept
        unknowns += scan["unknowns"]
        if dropped:
            notes.append(f"Dropped {dropped} web claims whose source never appeared in the search results.")
    if len(evidence) < THIN_EVIDENCE:
        notes.append(f"Thin evidence: only {len(evidence)} usable items. Treat everything here as speculation.")
    evidence = [{"id": f"E{n}", **item} for n, item in enumerate(evidence, 1)]
    return {"evidence": evidence, "unknowns": unknowns, "notes": notes, "evidence_done": True}


def check_files(items: list[dict], docs: dict[str, str]) -> tuple[list[dict], int]:
    kept = [{**i, "checked": "quote found in file"} for i in items if files.quoted_in(i["quote"], docs.get(i["source"], ""))]
    return kept, len(items) - len(kept)


def check_web(items: list[dict], seen: set[str]) -> tuple[list[dict], int]:
    kept = [{**i, "checked": "source found, wording not checked"} for i in items if clean_url(i["source"]) in seen]
    return kept, len(items) - len(kept)


def play_ring(run: dict, ring: int, llm: LLM, pool: ThreadPoolExecutor) -> dict:
    """Each lens works alone; only the merged ring is shared with the next one."""
    previous = run["effects"]
    parents = {e["id"] for e in previous if e["order"] == ring - 1} if ring > 1 else {"MOVE"}
    known = {e["id"] for e in run["evidence"]}
    jobs = {
        lens: pool.submit(llm.ask, prompts.forward(run, ring, lens, previous), schema.Effects, turn=n)
        for n, lens in enumerate(prompts.LENSES)
    }
    if ring > 1 and run.get("sim"):
        jobs[SIM] = pool.submit(llm.ask, prompts.read_sim(run, ring, previous), schema.SimEffects)
    happened = sim.event_ids(run["sim"]) if run.get("sim") else set()
    drafts: dict[str, dict] = {}
    failed = []
    for lens, job in jobs.items():
        try:
            effects = dump(job.result())["effects"]
        except LLMError:
            failed.append(lens)
            continue
        for effect in effects:
            if lens == SIM:
                effect["events"] = [e for e in dict.fromkeys(effect["events"]) if e in happened]
                if not effect["events"]:
                    continue
            clean = tidy(effect, ring, parents, known)
            if clean:
                drafts[f"d{len(drafts) + 1}"] = {**clean, "lens": lens}
    if len(jobs) - len(failed) < MIN_LENSES or not drafts:
        raise LLMError(f"only {len(jobs) - len(failed)} of {len(jobs)} lenses answered; not enough to trust")
    if failed:
        run["notes"].append(f"Order {ring} is missing these lenses: {', '.join(failed)}.")
    choice = dump(llm.ask(prompts.select(run, ring, drafts, KEEP[ring]), schema.Selection))
    kept, dropped = merge(drafts, choice, ring, KEEP[ring])
    return {"effects": previous + kept, "dropped": run.get("dropped", []) + dropped}


def tidy(effect: dict, ring: int, parents: set[str], known: set[str]) -> dict | None:
    """Drop broken links and set the label by rule, never by the model's own say-so.

    Only a first-order effect can be grounded: a cited reaction to a reaction is still a guess about a choice.
    """
    links = [p for p in dict.fromkeys(effect["parents"]) if p in parents]
    if not links:
        return None
    cited = [e for e in dict.fromkeys(effect["evidence"]) if e in known]
    basis = {1: "grounded" if cited else "inference", 2: "inference", 3: "speculation"}[ring]
    return {**effect, "parents": links, "evidence": cited, "order": ring, "basis": basis}


def merge(drafts: dict[str, dict], choice: dict, ring: int, keep: int) -> tuple[list[dict], list[dict]]:
    used: set[str] = set()
    kept = []
    for pick in choice["kept"]:
        if pick["id"] not in drafts or pick["id"] in used or len(kept) == keep:
            continue
        group = [pick["id"]] + [i for i in dict.fromkeys(pick["same_as"]) if i in drafts and i not in used and i != pick["id"]]
        used.update(group)
        effect = {k: v for k, v in drafts[pick["id"]].items() if k != "lens"}
        lenses = list(dict.fromkeys(drafts[i]["lens"] for i in group))
        events = list(dict.fromkeys(x for i in group for x in drafts[i].get("events", [])))
        kept.append({"id": f"{ring}.{len(kept) + 1}", **effect, "raised_by": lenses, "events": events})
    if not kept:
        raise LLMError(f"no order-{ring} effects survived merging")
    reasons = {d["id"]: d["reason"] for d in choice["dropped"]}
    dropped = [
        {"order": ring, "what": d["what"], "lens": d["lens"], "reason": reasons.get(i, "not selected")}
        for i, d in drafts.items()
        if i not in used
    ]
    return kept, dropped


def compare(run: dict, llm: LLM, pool: ThreadPoolExecutor) -> dict:
    meeting_job = pool.submit(llm.ask, prompts.meet(run), schema.Meeting)
    futures_job = pool.submit(llm.ask, prompts.futures(run), schema.Futures, turn=1)
    meeting = with_ids(dump(meeting_job.result()), "assumptions", "A")
    found = with_ids(dump(futures_job.result()), "futures", "F")["futures"]
    if len(found) < 2:
        raise LLMError("fewer than two distinct futures; the effects do not support a comparison")
    if not any(f["unwelcome"] for f in found):
        run["notes"].append("No unwelcome future was produced. Ask what is being avoided.")
    ids = {e["id"] for e in run["effects"]}
    for item in [*found, *meeting["steps"]]:
        item["effects"] = [i for i in item["effects"] if i in ids]
    options = [o for o in run["options"] if o["from"] != "suggested"]
    if not run.get("parent"):  # a replay keeps its parent's options so the two stay comparable
        options += [{"from": "suggested", "text": text} for text in meeting["suggested_options"][:2]]
        options = [{**o, "id": f"O{n}"} for n, o in enumerate(options, 1)]
    else:
        options = run["options"]
    return {"meeting": meeting, "futures": found, "options": options}


def stress(run: dict, llm: LLM, pool: ThreadPoolExecutor) -> dict[str, dict]:
    """Option id -> future id -> verdict. Each future is judged on its own."""
    jobs = {f["id"]: pool.submit(llm.ask, prompts.stress(run, f), schema.Verdicts, turn=n) for n, f in enumerate(run["futures"])}
    table: dict[str, dict] = {o["id"]: {} for o in run["options"]}
    for future, job in jobs.items():
        for v in dump(job.result())["verdicts"]:
            if v["option"] in table:
                table[v["option"]][future] = {"verdict": v["verdict"], "why": v["why"]}
    missing = sum(len(jobs) - len(row) for row in table.values())
    if missing:
        run["notes"].append(f"{missing} stress-test cells came back empty.")
    return table


def finish(run: dict, llm: LLM, pool: ThreadPoolExecutor) -> dict:
    plain = pool.submit(llm.prose, prompts.baseline(run), web=not run["offline"]) if run.get("want_baseline") else None
    result = {"brief": dump(llm.ask(prompts.brief(run), schema.Brief))}
    if run.get("parent"):
        before = store.load(run["parent"])
        result["change"] = dump(llm.ask(prompts.change(before, {**run, **result}), schema.Change))
    if plain:
        result["baseline"] = plain.result()
    return result


def fork(parent: dict, what_if: str) -> dict:
    """Same evidence, players, goal and options. One thing changed."""
    if parent["status"] != "done":
        raise ValueError(f"{parent['id']} is {parent['status']}; only finished runs can be forked")
    keep = ("want", "horizon", "files", "offline", "models", "evidence", "unknowns", "back", "options", "rounds")
    parent.setdefault("rounds", 0)
    # Runs from before the rehearsal existed have no usable cast; a new one is made.
    people = {k: parent[k] for k in ("players", "calendar")} if parent.get("calendar") is not None else {}
    joined = "; and ".join(filter(None, [parent.get("what_if"), what_if]))
    return store.create(
        parent["move"], **{k: parent[k] for k in keep}, **people, evidence_done=True, parent=parent["id"], what_if=joined, difference=what_if
    )


def inject(parent: dict, what: str, number: int) -> dict:
    """Rewind to a round, drop an event in, and let the same players carry on from there."""
    if parent["status"] != "done" or not parent.get("sim"):
        raise ValueError(f"{parent['id']} has no finished rehearsal to drop an event into")
    if not 1 <= number <= parent["rounds"]:
        raise ValueError(f"round must be 1 to {parent['rounds']}")
    keep = ("want", "horizon", "files", "offline", "models", "evidence", "unknowns", "back", "options", "rounds", "players", "calendar")
    earlier = [i for i in parent.get("injected", []) if i["round"] <= number]
    return store.create(
        parent["move"], **{k: parent[k] for k in keep}, what_if=parent.get("what_if"), evidence_done=True, parent=parent["id"],
        injected=[*earlier, {"round": number, "what": what}], difference=f"{parent['calendar'][number - 1]}: {what}",
        effects=[e for e in parent["effects"] if e["order"] == 1], sim=sim.rewind(parent["sim"], number),
    )


def signs(run: dict) -> list[dict]:
    found = [{"id": a["id"], "sign": a["sign"], "look_by": a["look_by"], "about": a["assumption"]} for a in run["meeting"]["assumptions"]]
    found += [{"id": e["id"], "sign": e["first_sign"], "look_by": e["look_by"], "about": e["what"]} for e in run["effects"]]
    return found


def watch(run: dict, llm: LLM) -> dict:
    if run["status"] != "done":
        raise ValueError(f"{run['id']} is {run['status']}; nothing to watch yet")
    if run["offline"]:
        raise ValueError(f"{run['id']} was run offline; watch would send its signs to a search engine")
    today = date.today().isoformat()
    todo = signs(run)
    groups = [todo[i : i + 6] for i in range(0, len(todo), 6)]
    with ThreadPoolExecutor(WORKERS) as pool:
        replies = list(pool.map(lambda g: llm.search(prompts.watch(run, g, today), schema.SignChecks), groups))
    found = {}
    for reply in replies:
        for check in dump(reply.value)["checks"]:
            found[check["id"]] = settle(check, reply.urls)
    history = run.get("watch", [])
    last = {c["id"]: c["status"] for c in history[-1]["checks"]} if history else {}
    checks = []
    for sign in todo:
        check = found.get(sign["id"], {"id": sign["id"], "status": "unclear", "found": "Not checked.", "url": "", "date": "unknown"})
        if check["status"] == "not_seen" and overdue(sign["look_by"], today):
            check["status"] = "missed"
        checks.append({**sign, **check, "changed": check["status"] != last.get(sign["id"], "not_seen")})
    entry = {"date": today, "checks": checks}
    run["watch"] = [*history, entry]
    store.save(run)
    return entry


def settle(check: dict, seen: set[str]) -> dict:
    """A sign only counts as seen if its page really came up in the search."""
    if check["status"] in ("seen", "partly") and clean_url(check["url"]) not in seen:
        return {**check, "status": "unclear", "found": f"Source not confirmed: {check['found']}"}
    return check


def overdue(look_by: str, today: str) -> bool:
    try:
        return date.fromisoformat(look_by) < date.fromisoformat(today)
    except ValueError:
        return False
