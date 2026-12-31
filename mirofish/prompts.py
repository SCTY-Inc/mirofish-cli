"""Prompts. Kept together so the method can be read, argued with and changed in one place."""

from __future__ import annotations

import json

LENSES = {
    "money": "Money and markets: prices, funding, competitors, buyers, what becomes scarce and who controls it.",
    "rules": "Rules and institutions: laws, regulators, courts, procurement, standards, who sets the new norm.",
    "people": "People and daily life: habits, trust, status, and especially who stays silent or does not care, and why.",
    "systems": "Technology, infrastructure and environment: what gets built, overloaded, depleted or made obsolete.",
    "opposition": "The strongest honest opposition: the smartest people against this, their best case, and what they do about it.",
    "distortion": "Distortion: how this gets misread, mocked, copied badly, gamed or exploited, and by whom.",
}

RING = {
    1: "FIRST ORDER: what directly happens because of the move? Parents must be [\"MOVE\"].",
    2: "SECOND ORDER: how do others respond to the first-order effects? Backlash, workarounds, copycats, bottlenecks, "
       "loops that feed themselves. Parents must be first-order ids. Prefer effects caused by two or more of them colliding.",
    3: "THIRD ORDER: once those responses settle, what is the new normal? Who holds power, what is scarce, which rules "
       "now apply. Parents must be second-order ids.",
}


def data(name: str, value) -> str:
    body = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1)
    return f'<data name="{name}">\n{body}\n</data>'


def situation(run: dict) -> str:
    parts = [data("move", run["move"]), data("horizon", run["horizon"])]
    if run.get("what_if"):
        parts.append(data("also assume this is true", run["what_if"]))
    for event in run.get("injected", []):
        parts.append(data("event that also happens", f"{run['calendar'][event['round'] - 1]}: {event['what']}"))
    return "\n".join(parts)


def research(run: dict, today: str) -> str:
    return f"""Today is {today}. Research the current, real situation around a move someone is considering.
{situation(run)}
{data("what they want", run["want"])}

Search the web. Find 8 to 14 pieces of evidence that would change how this plays out: recent events, rules in force or
pending, what key players have said or done, money, public reaction, and comparable moves made before and what followed.
Look for evidence against the move as hard as evidence for it. Prefer primary sources and the last 18 months.
For each: claim (one sentence), quote (the closest wording you saw), source (exact URL you opened or were shown),
date (YYYY-MM-DD, or "unknown"), kind. Use "opinion" for what someone argues or predicts.
Put what you could not find in unknowns. Never fill a gap from memory."""


def read_files(run: dict, docs: dict[str, str]) -> str:
    return f"""Pull out the evidence in these documents that matters for a move someone is considering.
{situation(run)}
{chr(10).join(data(f"file: {name}", text) for name, text in docs.items())}

Return up to 15 items. quote must be copied word for word from the file. source is the exact file name.
date is the date the text gives, or "unknown". Put important things the files leave open in unknowns."""


def cast(run: dict) -> str:
    return f"""Cast the 8 to 10 players whose choices decide how this move plays out. They will act it out over time.
{situation(run)}
{data("evidence", evidence(run))}

Include whoever makes the move (is_mover true for exactly one), ordinary people affected and not just institutions, someone
with real power to stop it, someone who gains if it fails, and someone who may not notice or care.
Name roles, groups or organisations, never a named private or public individual. Make each a specific one with a stake
("a night-shift nurse who drives in", not "workers").
For each: wants; fears; can_do; cannot (hard limits: money, law, time, attention); can_see (what really reaches them);
secret (a private pressure or plan that others do not know and that could change what they do); hears_at_start (would they
learn of the move when it is made?).
calendar: exactly {run["rounds"]} dates or periods that split the horizon, closer together at the start, such as "June 2027"."""


def persona(player: dict) -> dict:
    # can_do is left out on purpose: listing an option to a model makes it far more likely to pick it.
    return {k: player[k] for k in ("name", "wants", "fears", "cannot", "can_see", "secret")}


def background(run: dict, player: dict) -> str:
    """Public facts for everyone. Private files, the goal and the options only for whoever makes the move."""
    public = [e["claim"] for e in run["evidence"] if e["kind"] == "fact" and not from_file(e)]
    parts = [data("public background", public)]
    if run.get("what_if"):
        parts.append(data("also true", run["what_if"]))
    if player["is_mover"]:
        parts += [data("what you are trying to reach", run["want"]), data("what only you know", [e["claim"] for e in run["evidence"] if from_file(e)])]
    return "\n".join(parts)


def from_file(item: dict) -> bool:
    return item["checked"].startswith("quote")


def turn(run: dict, player: dict, seen: dict, when: str) -> str:
    others = {p["id"]: p["name"] for p in run["players"] if p["id"] != player["id"]}
    return f"""Play this part honestly, as the real one would behave, not as a story needs.
{data("you", persona(player))}
{background(run, player)}
{data("what you have lived through", seen["history"])}
{data("others you could reach", others)}

It is now {when}. What is the one thing you do in this period?
- Act only on what has reached you. If nothing has, you are living your normal life.
- Waiting, ignoring it and not caring are common and real. You owe nobody agreement or a reply.
- You also have months to act in and wants of your own. If something you tried was blocked or ignored, change tack: go
  around it, find another ally, use what you know, or give up. Do not repeat yourself.
- kind: act (do something with consequences), say (tell someone something), wait, or leave (walk away for good).
- what: the concrete thing, in the third person. No direct quotes.
- tell: ids of those you deliberately let know, or ["everyone"] if public. Empty if you keep it quiet.
- why: your real reason, which nobody else will see. remember: a note to your future self."""


def referee(run: dict, sim: dict, current: dict) -> str:
    moves = [{k: m[k] for k in ("id", "player", "kind", "what", "tell")} for m in current["moves"]]
    past = [{"when": r["when"], "events": [{k: e[k] for k in ("id", "what")} for e in r["events"]], "world": r["world"]} for r in sim["rounds"]]
    return f"""You referee a rehearsal. Players have each made a move at the same time, without seeing the others' moves.
{situation(run)}
{data("evidence", evidence(run))}
{data("players", [{k: p[k] for k in ("id", "name", "can_do", "cannot", "can_see")} for p in run["players"]])}
{data("so far", [{k: sim["opening"][k] for k in ("id", "what")}, *past])}
{data("happens this period regardless", [{k: e[k] for k in ("id", "what")} for e in current["events"]])}
{data(f"moves in {current['when']}", moves)}

Decide what really comes of these moves, as 2 to 6 events. Be a hard, fair referee.
- Moves can fail, collide, backfire or go unnoticed. Do not reward good intentions.
- Judge by how much time passes in this period. Over months, requests get answered, deals close or die, money runs out and
  rivals move. Settle what is pending with a clear yes, no or consequence. "Nothing changes" is rarely the honest answer.
- Look for collisions: two moves that change each other's result, or a quiet move that lands on someone who did not see it coming.
- A move beyond what a player can do does not work.
- causes: ids of the moves or earlier events that brought it about. Never introduce anything they did not cause.
- seen_by: ids of the players it would really reach, or ["everyone"] if widely public. Most things reach few people.
- world: where things stand now, in 3 sentences, including what is building up unseen."""


def timeline(run: dict) -> list[dict]:
    sim = run["sim"]
    names = {p["id"]: p["name"] for p in run["players"]}
    rounds = [
        {
            "when": r["when"],
            "moves": [{"id": m["id"], "who": names[m["player"]], "what": m["what"], "why": m["why"]} for m in r["moves"]],
            "events": [{k: e[k] for k in ("id", "what", "causes")} for e in r["events"]],
        }
        for r in sim["rounds"]
    ]
    return [{"when": "start", "events": [{"id": "X0.1", "what": sim["opening"]["what"]}]}, *rounds]


def story(run: dict) -> str:
    return f"""Tell what happened in this rehearsal.
{situation(run)}
{data("rehearsal", timeline(run))}

story: what happened and why it went that way, in 4 or 5 sentences. Only what is in the rehearsal.
turning_point: the one moment after which things could not go back, and turning_point_event: its event id.
surprise: what came from players colliding that nobody intended. Say "Nothing" if nothing did."""


def read_sim(run: dict, ring: int, previous: list[dict]) -> str:
    return f"""A move was acted out by simulated players. Find what the rehearsal shows about its order-{ring} effects.
{situation(run)}
{data("rehearsal", timeline(run))}
{data("evidence", evidence(run))}
{data("effects so far", [slim(e) for e in previous])}

{RING[ring]}
Give up to 3. Use only what grew out of what players did to each other, not general reasoning you could do without it.
Return none if it shows none.
- events: ids of the rehearsal events (X...) that show it. what and because: state it about the real world, not the rehearsal.
- who_acts, gains, pays: specific groups. first_sign: something a stranger could look up. look_by: YYYY-MM-DD.
- evidence: E ids that directly support it, or empty."""


def interview(run: dict, player: dict, seen: dict, question: str) -> str:
    return f"""Stay in this part and answer a question about what you lived through.
{data("you", persona(player))}
{background(run, player)}
{data("what you have lived through", seen["history"])}
{data("question", question)}

answer: first person, honest and specific, up to 90 words. If you never heard about it, say so. Do not claim to know what
never reached you.
would_have_changed_my_mind: the one concrete thing that would have made you act differently."""


def forward(run: dict, ring: int, lens: str, previous: list[dict]) -> str:
    prior = data("effects so far", [slim(e) for e in previous]) if previous else ""
    return f"""Play a move forward. Your only lens: {LENSES[lens]}
{situation(run)}
{data("evidence", evidence(run))}
{data("players", [{k: p[k] for k in ("name", "wants", "fears", "can_do", "can_see")} for p in run["players"]])}
{prior}

{RING[ring]}
Give the 3 effects that matter most through your lens. Skip anything generic enough to be true of any similar move.
- who_acts: the specific player whose choice or constraint drives this.
- what: one sentence on what changes. Name people and groups; never start with "they".
- because: the mechanism, from that player's incentives or limits.
- first_sign: something a stranger could look up and confirm. look_by: YYYY-MM-DD, by when it should show if you are right.
- gains, pays: who is better and worse off.
- evidence: ids that directly support this. Leave empty if none do; that is normal and honest."""


def select(run: dict, ring: int, drafts: dict[str, dict], keep: int) -> str:
    return f"""Several analysts worked separately. Merge their order-{ring} effects.
{situation(run)}
{data("drafts", [{"id": i, **slim(d)} for i, d in drafts.items()])}

Keep at most {keep}. For each kept effect, list drafts that say the same thing in same_as.
Keep what would change a decision, including uncomfortable or unpopular effects. Keep effects that contradict each other.
Drop what is generic, a stretch, or not really caused by its parents, and say why in a few words."""


def back(run: dict) -> str:
    return f"""Work backwards from a wanted future to today.
{situation(run)}
{data("the future they want", run["want"])}
{data("evidence", evidence(run))}

Do not assume the move succeeds or is even the right route. List 5 to 7 things that must become true, starting from the
wanted future and ending with what must be true soonest. For each: by (YYYY-MM-DD), control (ours, partly, theirs),
and needs (what it depends on).
Then say who gains and who pays in that future, and who is affected but has not been asked."""


def meet(run: dict) -> str:
    return f"""Compare where a move leads with what a wanted future requires.
{situation(run)}
{data("the future they want", run["want"])}
{data("where the move leads", [slim(e) for e in run["effects"]])}
{data("what must become true", run["back"]["steps"])}
{data("options already on the table", run["options"])}

For each step: is it helped, blocked or untouched by the move, and by which effects?
gap: the most important thing the wanted future needs that nothing here provides.
assumptions: the 4 or 5 beliefs this plan rests on that could really break. For each: what would break it, a sign a
stranger could look up, look_by (YYYY-MM-DD), one action to protect it, and one hedge in case it fails anyway.
suggested_options: at most 2 clearly different options not already on the table that would close the gap."""


def futures(run: dict) -> str:
    return f"""Turn these effects into 4 distinct futures.
{situation(run)}
{data("effects", [slim(e) for e in run["effects"]])}

Each future is a different way the main uncertainties resolve, not the same story in better and worse versions.
Each must lead to a different decision (so_we_should). If two lead to the same decision, replace one.
At least one must be unwelcome: a future the person would rather not think about.
story: 3 sentences, present tense. hinges_on: the one uncertainty that puts us here rather than elsewhere.
effects: ids that are strongest in this future. Give no probabilities."""


def stress(run: dict, future: dict) -> str:
    return f"""Imagine this future has happened. Judge each option inside it. Do not soften the future to help an option.
{situation(run)}
{data("the future they want", run["want"])}
{data("the future that happened", {k: future[k] for k in ("name", "story", "hinges_on")})}
{data("options", run["options"])}

For every option id: holds (works as is), adapt (works only if changed; say how), or fails.
Use adapt only if it fails unchanged and one specific, affordable change saves it. why: under 20 words."""


def brief(run: dict) -> str:
    return f"""Write the decision brief for someone with two minutes.
{situation(run)}
{data("the future they want", run["want"])}
{data("effects", [slim(e) for e in run["effects"]])}
{data("futures", run["futures"])}
{data("options", run["options"])}
{data("how each option does in each future", run["stress"])}
{data("path back", run["back"])}
{data("where they meet", run["meeting"])}
{data("one acted-out rehearsal", run["sim"]["story"]) if run.get("sim") else ""}

bottom_line: 2 sentences. Recommend something, and name the condition that would change it.
do_now: 2 to 4 concrete actions for the next 60 days, each starting with a verb.
not_obvious: the one second- or third-order effect that most changes the decision, and that a first look would miss.
best_case_against: the strongest honest argument against the recommendation.
likely_misreading: how critics or bystanders will misdescribe this move, in their words.
weakest_link: the id of the effect the conclusion leans on that is most likely to be wrong, and why."""


def change(before: dict, after: dict) -> str:
    def view(run):
        return {
            "bottom line": run["brief"]["bottom_line"],
            "effects": [slim(e) for e in run["effects"]],
            "futures": [{k: f[k] for k in ("name", "hinges_on", "so_we_should")} for f in run["futures"]],
            "stress": run["stress"],
        }

    return f"""The same move was played twice. The second time, one thing was different.
{data("move", before["move"])}
{data("what was different", after.get("difference") or after["what_if"])}
{data("original", view(before))}
{data("with the difference", view(after))}

Say what the difference changes. Ignore changes in wording and anything the difference did not cause.
decision_changes is true only if a different option should now be chosen. An extra precaution on the same option is false."""


def watch(run: dict, signs: list[dict], today: str) -> str:
    return f"""Today is {today}. Check whether these early signs have appeared since {run["created"][:10]}.
{situation(run)}
{data("signs", signs)}

Search the web for each. seen: clearly happened after that date. partly: moving that way, or only some of it.
not_seen: you looked properly and it has not happened. unclear: you could not tell.
found: one sentence on what you found. url: the exact page (empty if none). date: when it happened, or "unknown".
Something that was already true before {run["created"][:10]} is not_seen."""


def baseline(run: dict) -> str:
    options = "\n".join(f"- {o['text']}" for o in run["options"] if o["from"] != "suggested")
    return f"""I'm considering this move: {run["move"]}
What I want: {run["want"]}
Horizon: {run["horizon"]}
Options:
{options}

What are the first, second and third-order effects, and what should I do? Keep it to about a page."""


def evidence(run: dict) -> list[dict]:
    return [{k: e[k] for k in ("id", "claim", "date", "kind")} for e in run["evidence"]]


def slim(effect: dict) -> dict:
    keys = ("id", "order", "parents", "who_acts", "what", "because", "gains", "pays", "basis")
    return {k: effect[k] for k in keys if k in effect}
