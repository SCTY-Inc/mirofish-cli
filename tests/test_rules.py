"""The checks that keep a run honest. Pure functions, no models involved."""

import json

import pytest

from mirofish import engine, files, llm, prompts, schema


def draft(**changes):
    base = {
        "parents": ["MOVE"], "who_acts": "a", "what": "w", "because": "b", "first_sign": "s",
        "look_by": "2030-01-01", "gains": [], "pays": [], "evidence": [],
    }
    return {**base, **changes}


def test_effect_without_a_real_parent_is_dropped():
    assert engine.tidy(draft(parents=["9.9"]), 2, {"1.1"}, set()) is None


def test_invented_evidence_does_not_count():
    effect = engine.tidy(draft(evidence=["E99"]), 1, {"MOVE"}, {"E1"})
    assert effect["evidence"] == [] and effect["basis"] == "inference"


def test_only_first_order_can_be_grounded():
    assert engine.tidy(draft(evidence=["E1"]), 1, {"MOVE"}, {"E1"})["basis"] == "grounded"
    assert engine.tidy(draft(parents=["1.1"], evidence=["E1"]), 2, {"1.1"}, {"E1"})["basis"] == "inference"
    assert engine.tidy(draft(parents=["2.1"], evidence=["E1"]), 3, {"2.1"}, {"E1"})["basis"] == "speculation"


def test_merge_counts_lenses_once_and_never_reuses_a_draft():
    drafts = {
        "d1": draft(what="one", lens="money"), "d2": draft(what="same", lens="rules"),
        "d3": draft(what="again", lens="money"), "d4": draft(what="other", lens="people"),
    }
    choice = {
        "kept": [{"id": "d1", "same_as": ["d2", "d3", "d1", "nope"]}, {"id": "d2", "same_as": []}, {"id": "ghost", "same_as": []}],
        "dropped": [{"id": "d4", "reason": "generic"}],
    }
    kept, dropped = engine.merge(drafts, choice, 1, 6)
    assert [e["id"] for e in kept] == ["1.1"]
    assert kept[0]["raised_by"] == ["money", "rules"]
    assert [(d["what"], d["reason"]) for d in dropped] == [("other", "generic")]


def test_merge_respects_the_limit_and_fails_when_nothing_survives():
    drafts = {f"d{n}": draft(lens="money") for n in range(5)}
    everything = {"kept": [{"id": i, "same_as": []} for i in drafts], "dropped": []}
    assert len(engine.merge(drafts, everything, 1, 2)[0]) == 2
    with pytest.raises(llm.LLMError):
        engine.merge(drafts, {"kept": [], "dropped": []}, 1, 2)


def test_web_claims_need_a_source_the_search_really_returned():
    items = [{"source": "https://a.org/page/"}, {"source": "https://made.up/x"}]
    kept, dropped = engine.check_web(items, {"https://a.org/page"})
    assert [k["source"] for k in kept] == ["https://a.org/page/"] and dropped == 1


def test_file_quotes_must_appear_in_the_named_file():
    docs = {"a.md": "The board said “we will   publish\nin May” this year.", "b.md": "nothing here"}
    good = {"quote": 'we will publish in May', "source": "a.md"}
    wrong_file, invented = {**good, "source": "b.md"}, {**good, "quote": "we will never publish it"}
    kept, dropped = engine.check_files([good, wrong_file, invented], docs)
    assert len(kept) == 1 and dropped == 2


def test_trivially_short_quotes_are_not_proof():
    assert not files.quoted_in("we will", "we will publish")


def test_sign_without_a_confirmed_page_is_not_seen():
    check = {"id": "A1", "status": "seen", "found": "x", "url": "https://made.up", "date": "unknown"}
    assert engine.settle(check, {"https://real.org"})["status"] == "unclear"
    assert engine.settle({**check, "url": "https://real.org/"}, {"https://real.org"})["status"] == "seen"


def test_overdue_ignores_vague_dates():
    assert engine.overdue("2026-01-01", "2026-06-01")
    assert not engine.overdue("2026-06-01", "2026-06-01")
    assert not engine.overdue("mid 2026", "2027-01-01")


def test_claude_transcript_keeps_only_urls_from_tools():
    lines = [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "see https://said-by-model.com"}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "content": 'Links: [{"url":"https://a.org/x"}]'}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "WebFetch", "input": {"url": "https://b.org/y#z"}}]}},
        {"type": "result", "is_error": False, "structured_output": {"k": 1}, "usage": {"output_tokens": 7}},
    ]
    value, urls, tokens = llm.parse_claude("\n".join(map(json.dumps, lines)), structured=True)
    assert value == {"k": 1} and tokens == 7
    assert urls == {"https://a.org/x", "https://b.org/y"}


def test_claude_error_result_raises():
    with pytest.raises(llm.LLMError):
        llm.parse_claude(json.dumps({"type": "result", "is_error": True, "result": "limit"}), structured=False)


def test_every_schema_is_strict():
    """OpenAI rejects a schema unless every object lists all its fields as required and allows no others."""

    def objects(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                yield node
            for child in node.values():
                yield from objects(child)
        elif isinstance(node, list):
            for child in node:
                yield from objects(child)

    def shapes(base):
        for shape in base.__subclasses__():
            yield shape
            yield from shapes(shape)

    for shape in shapes(schema.Shape):
        for obj in objects(shape.model_json_schema()):
            assert obj["additionalProperties"] is False
            assert set(obj["required"]) == set(obj["properties"])


def test_baseline_never_sees_options_the_tool_suggested():
    options = [{"from": "you", "text": "mine"}, {"from": "suggested", "text": "from the tool"}]
    prompt = prompts.baseline({"move": "m", "want": "w", "horizon": "1 year", "options": options})
    assert "mine" in prompt and "from the tool" not in prompt
