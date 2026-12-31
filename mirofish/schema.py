"""Shapes the models must return. Every field is required so both CLIs can enforce them."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(Shape):
    claim: str
    quote: str
    source: str
    date: str
    kind: Literal["fact", "opinion"]


class Scan(Shape):
    evidence: list[Evidence]
    unknowns: list[str]


class Player(Shape):
    name: str
    wants: str
    fears: str
    can_do: str
    cannot: str
    can_see: str
    secret: str
    is_mover: bool
    hears_at_start: bool


class Cast(Shape):
    players: list[Player]
    calendar: list[str]


class Turn(Shape):
    kind: Literal["act", "say", "wait", "leave"]
    what: str
    tell: list[str]
    why: str
    remember: str


class Event(Shape):
    what: str
    causes: list[str]
    seen_by: list[str]


class Outcome(Shape):
    events: list[Event]
    world: str


class Story(Shape):
    story: str
    turning_point: str
    turning_point_event: str
    surprise: str


class Answer(Shape):
    answer: str
    would_have_changed_my_mind: str


class Effect(Shape):
    parents: list[str]
    who_acts: str
    what: str
    because: str
    first_sign: str
    look_by: str
    gains: list[str]
    pays: list[str]
    evidence: list[str]


class Effects(Shape):
    effects: list[Effect]


class SimEffect(Effect):
    events: list[str]


class SimEffects(Shape):
    effects: list[SimEffect]


class Kept(Shape):
    id: str
    same_as: list[str]


class Dropped(Shape):
    id: str
    reason: str


class Selection(Shape):
    kept: list[Kept]
    dropped: list[Dropped]


class Step(Shape):
    what: str
    by: str
    control: Literal["ours", "partly", "theirs"]
    needs: str


class PathBack(Shape):
    steps: list[Step]
    who_gains: list[str]
    who_pays: list[str]
    not_asked: list[str]


class StepStatus(Shape):
    step: str
    status: Literal["helped", "blocked", "untouched"]
    effects: list[str]
    why: str


class Assumption(Shape):
    assumption: str
    breaks_if: str
    sign: str
    look_by: str
    protect: str
    hedge: str


class Meeting(Shape):
    steps: list[StepStatus]
    gap: str
    assumptions: list[Assumption]
    suggested_options: list[str]


class Future(Shape):
    name: str
    story: str
    hinges_on: str
    effects: list[str]
    so_we_should: str
    unwelcome: bool


class Futures(Shape):
    futures: list[Future]


class Verdict(Shape):
    option: str
    verdict: Literal["holds", "adapt", "fails"]
    why: str


class Verdicts(Shape):
    verdicts: list[Verdict]


class Brief(Shape):
    bottom_line: str
    do_now: list[str]
    not_obvious: str
    best_case_against: str
    likely_misreading: str
    weakest_link: str
    weakest_link_why: str


class Change(Shape):
    summary: str
    matters_more: list[str]
    matters_less: list[str]
    decision_changes: bool
    why: str


class SignCheck(Shape):
    id: str
    status: Literal["seen", "partly", "not_seen", "unclear"]
    found: str
    url: str
    date: str


class SignChecks(Shape):
    checks: list[SignCheck]
