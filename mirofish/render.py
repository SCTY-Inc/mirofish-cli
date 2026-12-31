"""Turn a run into a page a person can read."""

from __future__ import annotations

import json
from pathlib import Path

MARK = {"holds": "Holds", "adapt": "Adapt", "fails": "**Fails**"}
CONTROL = {"ours": "Ours", "partly": "Partly ours", "theirs": "Not ours"}
ORDER = {1: "First: what happens", 2: "Second: how others respond", 3: "Third: the new normal"}


def cell(text: str) -> str:
    return " ".join(str(text).replace("|", "/").split())


def table(head: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(map(cell, row)) + " |" for row in rows])


def brief(run: dict) -> str:
    if run["status"] != "done":
        note = f": {run['error']}" if run.get("error") else f" ({run['stage']})"
        return f"# {run['move']}\n\nThis run is {run['status']}{note}\n"
    b, out = run["brief"], [f"# {run['move']}"]
    out.append(f"**Wanted:** {run['want']}  \n**Horizon:** {run['horizon']}  \n**Run:** `{run['id']}`")
    if run.get("what_if"):
        out.append(f"**What if:** {run['what_if']}")
    if run.get("injected"):
        out.append("**Dropped in:** " + "; ".join(f"{run['calendar'][i['round'] - 1]}: {i['what']}" for i in run["injected"]))
    if run.get("change"):
        c = run["change"]
        out.append(f"## What the difference changes\n{c['summary']}\n\n**Decision changes: {'yes' if c['decision_changes'] else 'no'}.** {c['why']}")
    out.append(f"## Bottom line\n{b['bottom_line']}")
    out.append("**Do now**\n" + "\n".join(f"{n}. {x}" for n, x in enumerate(b["do_now"], 1)))
    out.append(f"**Easy to miss:** {b['not_obvious']}")
    out.append(f"**Best case against:** {b['best_case_against']}")
    out.append(f"**How it will be misread:** {b['likely_misreading']}")
    out.append(f"**Weakest link ({b['weakest_link']}):** {b['weakest_link_why']}")
    if run["notes"]:
        out.append("**Caution**\n" + "\n".join(f"- {n}" for n in run["notes"]))

    if run.get("sim"):
        out.append(rehearsal(run))

    out.append("## Playing it forward")
    for order, title in ORDER.items():
        rows = [
            [e["id"], e["who_acts"], e["what"], e["because"], ", ".join(e["parents"]), basis(e), found_by(e)]
            for e in run["effects"] if e["order"] == order
        ]
        out.append(f"### {title}\n" + table(["", "Who", "What", "Because", "From", "Basis", "Found by"], rows))

    out.append("## Four ways it could go" if len(run["futures"]) == 4 else "## Ways it could go")
    for f in run["futures"]:
        tag = " (unwelcome)" if f["unwelcome"] else ""
        out.append(f"**{f['id']}. {f['name']}**{tag}  \n{f['story']}  \n*Hinges on:* {f['hinges_on']}  \n*So:* {f['so_we_should']}")

    out.append("## Which options hold up")
    head = ["Option", *(f"{f['id']} {f['name']}" for f in run["futures"])]
    rows = []
    for o in run["options"]:
        label = f"{o['id']}. {o['text']}" + (" *(suggested)*" if o["from"] == "suggested" else "")
        rows.append([label, *(verdict(run["stress"][o["id"]].get(f["id"])) for f in run["futures"])])
    out.append(table(head, rows))

    meeting = run["meeting"]
    status = {s["step"]: s for s in meeting["steps"]}
    out.append("## Working back from what you want")
    rows = [
        [s["id"], s["what"], s["by"], CONTROL[s["control"]], status.get(s["id"], {}).get("status", "not judged")]
        for s in run["back"]["steps"]
    ]
    out.append(table(["", "Must become true", "By", "Control", "This move"], rows))
    out.append(f"**The gap:** {meeting['gap']}")
    back = run["back"]
    out.append(
        f"**Gains:** {'; '.join(back['who_gains'])}  \n**Pays:** {'; '.join(back['who_pays'])}  \n"
        f"**Not asked:** {'; '.join(back['not_asked'])}"
    )

    out.append("## Watch for")
    rows = [[a["id"], a["assumption"], a["sign"], a["look_by"], a["protect"], a["hedge"]] for a in meeting["assumptions"]]
    out.append(table(["", "We are assuming", "Warning sign", "By", "Protect it", "Hedge"], rows))
    if run.get("watch"):
        out.append(signs(run["watch"][-1]))

    out.append("## Evidence")
    out.append("\n".join(f"- **{e['id']}** {e['claim']} ({e['source']}, {e['date']}; {e['checked']})" for e in run["evidence"]) or "None.")
    if run["unknowns"]:
        out.append("**Could not find**\n" + "\n".join(f"- {u}" for u in run["unknowns"]))
    out.append(
        "---\n*A rehearsal, not a forecast. \"Grounded\" means a first-order effect cites evidence; it is still a prediction. Second order is inference, third is speculation. "
        "\"Found by\" shows which separate passes raised the effect; it is not a probability. "
        "Rehearsal players are invented and speak for nobody real.*"
    )
    return "\n\n".join(out) + "\n"


def rehearsal(run: dict) -> str:
    story = run["sim"]["story"]
    where = f" ({story['turning_point_event']})" if story["turning_point_event"] else ""
    only = [e["id"] for e in run["effects"] if e["raised_by"] == ["rehearsal"]]
    added = f"Effects only the rehearsal found: {', '.join(only)}." if only else "The rehearsal found nothing the analysis missed."
    return (
        f"## What happened when it was acted out\n{story['story']}\n\n**Turning point{where}:** {story['turning_point']}\n\n"
        f"**Nobody planned:** {story['surprise']}\n\n{added} One play-through is one way it could go. "
        f"See every move with `mirofish replay {run['id']}`."
    )


def found_by(effect: dict) -> str:
    events = f" ({', '.join(effect['events'])})" if effect.get("events") else ""
    return ", ".join(effect["raised_by"]) + events


def timeline(run: dict) -> str:
    names = {p["id"]: p["name"] for p in run["players"]}
    sim, out = run["sim"], [f"# {run['move']}", run["sim"].get("story", {}).get("story", "Still playing.")]
    out.append("## Players\n" + "\n".join(f"- **{p['id']}** {p['name']}" for p in run["players"]))
    for r in sim["rounds"]:
        moves = [f"- **{names[m['player']]}**: {m['what']}" + (f" *({m['why']})*" if m["why"] else "") for m in r["moves"] if m["kind"] != "wait"]
        idle = [names[m["player"]] for m in r["moves"] if m["kind"] == "wait"]
        if idle:
            moves.append(f"- *Doing nothing:* {'; '.join(idle)}")
        events = [f"- **{e['id']}** {'(dropped in) ' if e.get('injected') else ''}{e['what']} *[{seen(e, names)}]*" for e in r["events"]]
        out.append(f"## Round {r['number']}: {r['when']}\n" + "\n".join(moves) + "\n\nWhat came of it:\n" + "\n".join(events or ["- Nothing."]))
    return "\n\n".join(out) + "\n"


def seen(event: dict, names: dict) -> str:
    if "everyone" in event["seen_by"]:
        return "everyone sees it"
    return "seen by " + "; ".join(names[i] for i in event["seen_by"]) if event["seen_by"] else "nobody notices"


def replay_page(run: dict) -> str:
    sim = run["sim"]
    payload = {
        "move": run["move"], "story": sim["story"]["story"], "turning": sim["story"]["turning_point_event"],
        "opening": sim["opening"], "rounds": sim["rounds"],
        "players": [{k: p[k] for k in ("id", "name", "wants", "fears", "secret")} for p in run["players"]],
    }
    # "<" is escaped so nothing a model wrote can close the script tag.
    data = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return Path(__file__).with_name("replay.html").read_text(encoding="utf-8").replace("__DATA__", data)


def answers(items: list[dict]) -> str:
    return "\n\n".join(
        f"**{a['name']}** (simulated)\n{a['answer']}\n*Would have changed my mind:* {a['would_have_changed_my_mind']}" for a in items
    )


def basis(effect: dict) -> str:
    return f"{effect['basis']} ({', '.join(effect['evidence'])})" if effect["evidence"] else effect["basis"]


def verdict(v: dict | None) -> str:
    return f"{MARK[v['verdict']]}: {v['why']}" if v else "not judged"


def signs(entry: dict) -> str:
    shown = [c for c in entry["checks"] if c["status"] in ("seen", "partly", "missed")]
    quiet = len(entry["checks"]) - len(shown)
    lines = [f"**Checked {entry['date']}:** {len(shown)} signs moved or came due, {quiet} quiet or unclear."]
    lines += [f"- **{c['status']}** {c['id']}: {c['sign']} {c['found']} {c['url']}".rstrip() for c in shown]
    return "\n".join(lines)
