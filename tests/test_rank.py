"""Unit tests for ranking: the request, the response, and the retries.

rank_clusters runs against a fake client, so nothing here needs a key or a network.
"""

import json
from contextlib import contextmanager
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from sift import rank
from sift.config import Config, Feed
from sift.rank import (
    RANKING_SCHEMA,
    SYSTEM_PROMPT,
    RankError,
    build_call_kwargs,
    build_payload,
    build_prompt,
    parse_response,
    rank_clusters,
)
from sift.fetch import Item


def make_config(**overrides) -> Config:
    base = dict(
        feeds=(Feed("Feed A", "https://a", None, 1.0),),
        model="claude-opus-4-8",
        max_items_per_digest=10,
        interest_profile="I care about agentic dev tooling and model releases.",
    )
    base.update(overrides)
    return Config(**base)


def fake_response(stories, stop_reason="end_turn", in_tokens=1000, out_tokens=500):
    text = json.dumps({"stories": stories})
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        usage=SimpleNamespace(input_tokens=in_tokens, output_tokens=out_tokens),
    )


def valid_story(**overrides):
    base = dict(
        cluster_ids=[0],
        title="A thing happened",
        category="tooling",
        score=7,
        rationale="Relevant to dev tooling.",
        summary="One sentence. Two sentence.",
        needs_verification=False,
    )
    base.update(overrides)
    return base


def test_parse_response_extracts_and_validates_stories():
    response = fake_response([valid_story()])

    result = parse_response(response, cluster_count=1, model="claude-opus-4-8")

    assert len(result.stories) == 1
    assert result.stories[0]["title"] == "A thing happened"
    assert result.input_tokens == 1000
    assert result.output_tokens == 500
    assert result.model == "claude-opus-4-8"


def test_parse_response_clamps_out_of_range_score():
    response = fake_response([valid_story(score=99)])

    result = parse_response(response, cluster_count=1, model="m")

    assert result.stories[0]["score"] == 10


def test_parse_response_drops_invalid_cluster_ids():
    response = fake_response([valid_story(cluster_ids=[5, 0])])

    result = parse_response(response, cluster_count=1, model="m")

    assert result.stories[0]["cluster_ids"] == [0]


def test_parse_response_drops_story_with_all_invalid_cluster_ids():
    # All ids out of range -> story is unmappable -> dropped, not misattributed to cluster 0.
    response = fake_response([valid_story(cluster_ids=[7, 8]), valid_story(title="ok")])

    result = parse_response(response, cluster_count=1, model="m")

    assert [s["title"] for s in result.stories] == ["ok"]


def test_parse_response_falls_back_unknown_category():
    response = fake_response([valid_story(category="not_a_category")])

    result = parse_response(response, cluster_count=1, model="m")

    assert result.stories[0]["category"] == "models_research"


def test_parse_response_raises_on_refusal():
    response = fake_response([], stop_reason="refusal")

    with pytest.raises(RankError, match="refused"):
        parse_response(response, cluster_count=1, model="m")


def test_parse_response_raises_on_truncation():
    response = fake_response([valid_story()], stop_reason="max_tokens")

    with pytest.raises(RankError, match="truncated"):
        parse_response(response, cluster_count=1, model="m")


def test_parse_response_raises_when_no_text_block():
    response = SimpleNamespace(
        stop_reason="end_turn",
        content=[SimpleNamespace(type="thinking", thinking="")],
        usage=SimpleNamespace(input_tokens=1, output_tokens=1),
    )

    with pytest.raises(RankError, match="no text block"):
        parse_response(response, cluster_count=1, model="m")


def test_build_payload_collapses_cluster_sources():
    clusters = [[
        Item("Title", "https://x", "Feed A", None, "summary"),
        Item("Title dup", "https://y", "Feed B", None, "other"),
    ]]

    payload = build_payload(clusters)

    assert payload[0]["id"] == 0
    assert payload[0]["sources"] == ["Feed A", "Feed B"]


def test_build_call_kwargs_omits_thinking_when_off():
    cfg = make_config(thinking="off")

    kwargs = build_call_kwargs([], cfg)

    assert "thinking" not in kwargs
    assert kwargs["output_config"]["format"]["type"] == "json_schema"
    assert "effort" not in kwargs["output_config"]


def test_build_call_kwargs_adds_adaptive_thinking_and_effort():
    cfg = make_config(thinking="adaptive", effort="low")

    kwargs = build_call_kwargs([], cfg)

    assert kwargs["thinking"] == {"type": "adaptive"}
    assert kwargs["output_config"]["effort"] == "low"


def test_build_prompt_includes_mute_topics():
    cfg = make_config(mute=("chatbot drama", "ai doom"))

    prompt = build_prompt([], cfg)

    assert "chatbot drama" in prompt
    assert "ai doom" in prompt


def test_build_prompt_includes_boost_watchlist():
    cfg = make_config(boost=("Ford", "in-house AI"))

    prompt = build_prompt([], cfg)

    assert "Ford" in prompt
    assert "in-house AI" in prompt
    assert "raise their importance score" in prompt.lower()


def test_build_prompt_omits_boost_when_empty():
    prompt = build_prompt([], make_config(boost=()))

    assert "watchlist" not in prompt.lower()


def test_build_prompt_includes_nondefault_source_weights():
    cfg = make_config(
        feeds=(Feed("Trusted", "https://t", None, 2.0), Feed("Normal", "https://n", None, 1.0)),
    )

    prompt = build_prompt([], cfg)

    assert "Trusted (x2)" in prompt
    assert "Normal" not in prompt  # weight 1.0 is the default; not surfaced


# --- prompt ---------------------------------------------------------------


def test_system_prompt_lets_the_model_leave_clusters_out():
    prompt = " ".join(SYSTEM_PROMPT.split())

    assert "Include every input cluster" not in prompt
    assert "may leave clusters out" in prompt
    assert "A story is one event or announcement" in prompt
    assert "one author's roundup" in prompt
    assert "continues" in prompt


def test_build_prompt_lists_recent_story_ids_and_titles():
    recent = [{"id": "2026-50#3", "title": "Earlier chip deal"}]

    prompt = build_prompt([], make_config(), recent)

    assert "2026-50#3" in prompt and "Earlier chip deal" in prompt
    assert "Recent stories" not in build_prompt([], make_config())


# --- schema and continues -------------------------------------------------


def test_schema_requires_a_nullable_continues():
    story_schema = RANKING_SCHEMA["properties"]["stories"]["items"]

    assert story_schema["properties"]["continues"]["type"] == ["string", "null"]
    assert "continues" in story_schema["required"]


@pytest.mark.parametrize(
    "given, kept",
    [("2026-50#3", "2026-50#3"), ("2026-50#9", None), (None, None), ("", None)],
)
def test_continues_must_name_a_recent_story(given, kept):
    response = fake_response([valid_story(continues=given)])

    result = parse_response(response, 1, "m", recent_ids={"2026-50#3"})

    assert result.stories[0]["continues"] == kept


def test_repeated_cluster_ids_are_listed_once():
    result = parse_response(fake_response([valid_story(cluster_ids=[1, 0, 1])]), 2, "m")

    assert result.stories[0]["cluster_ids"] == [1, 0]


def test_parse_response_raises_when_the_schema_was_not_enforced():
    response = fake_response([], stop_reason="schema_enforcement_failed")

    with pytest.raises(RankError, match="schema"):
        parse_response(response, 1, "m")


# --- per-model request ----------------------------------------------------


@pytest.mark.parametrize("thinking", ["off", "adaptive"])
def test_opus_5_6_never_sends_thinking_and_always_sends_effort(thinking):
    cfg = make_config(model="claude-opus-5-6", thinking=thinking)

    kwargs = build_call_kwargs([], cfg)

    assert "thinking" not in kwargs
    assert kwargs["output_config"]["effort"] == "medium"
    assert build_call_kwargs([], make_config(model="claude-opus-5-6", effort="high"))[
        "output_config"
    ]["effort"] == "high"


def test_response_limit_leaves_room_for_thinking():
    assert build_call_kwargs([], make_config())["max_tokens"] == 64000


# --- the call: refusal fallback and dropped streams -----------------------


class FakeClient:
    """Stands in for anthropic.Anthropic; each call takes the next outcome."""

    api_key = "test"

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.messages = self

    def stream(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)

        @contextmanager
        def opened():
            def final():
                if isinstance(outcome, BaseException):
                    raise outcome
                return outcome

            yield SimpleNamespace(get_final_message=final)

        return opened()


def use_client(monkeypatch, *outcomes) -> FakeClient:
    client = FakeClient(*outcomes)
    monkeypatch.setattr(rank, "BUSY_PAUSES", ())
    monkeypatch.setattr(anthropic, "Anthropic", lambda max_retries: client)
    return client


def two_model_config(**overrides):
    return make_config(
        model="claude-opus-5-6", fallback_model="claude-opus-4-8", effort="medium", **overrides
    )


CLUSTERS = [[Item("Title", "https://x", "Feed A", None, "summary")]]


def refusal():
    return fake_response([], stop_reason="refusal", in_tokens=1_000_000, out_tokens=0)


def test_one_answer_costs_one_call(monkeypatch):
    client = use_client(monkeypatch, fake_response([valid_story()], in_tokens=1_000_000))

    result = rank_clusters(CLUSTERS, two_model_config(), [])

    assert (result.model, result.fallback) == ("claude-opus-5-6", False)
    assert result.cost_usd == pytest.approx(4.0 + 500 * 20 / 1_000_000)
    assert len(client.calls) == 1


def test_refusal_is_retried_on_the_fallback_model_and_both_are_paid(monkeypatch):
    answer = fake_response([valid_story()], in_tokens=1_000_000, out_tokens=1_000_000)
    client = use_client(monkeypatch, refusal(), answer)

    result = rank_clusters(CLUSTERS, two_model_config(), [])

    assert (result.model, result.fallback) == ("claude-opus-4-8", True)
    assert result.cost_usd == pytest.approx(4.0 + 5.0 + 25.0)
    assert (result.input_tokens, result.output_tokens) == (2_000_000, 1_000_000)
    first, second = client.calls
    assert [first["model"], second["model"]] == ["claude-opus-5-6", "claude-opus-4-8"]
    assert first["output_config"]["format"] == second["output_config"]["format"]
    assert first["messages"] == second["messages"]


def test_refusing_twice_raises(monkeypatch):
    client = use_client(monkeypatch, refusal(), refusal())

    with pytest.raises(RankError, match="refused"):
        rank_clusters(CLUSTERS, two_model_config(), [])

    assert len(client.calls) == 2


def test_refusal_without_a_fallback_model_is_not_retried(monkeypatch):
    client = use_client(monkeypatch, refusal())

    with pytest.raises(RankError, match="refused"):
        rank_clusters(CLUSTERS, make_config(), [])

    assert len(client.calls) == 1


def test_an_unpriced_attempt_makes_the_total_unknown(monkeypatch):
    use_client(monkeypatch, fake_response([valid_story()]))

    result = rank_clusters(CLUSTERS, make_config(model="some-future-model"), [])

    assert result.cost_usd is None


@pytest.mark.parametrize(
    "drop",
    [
        httpx.RemoteProtocolError("peer closed"),
        httpx.ReadError("reset"),
        httpx.ReadTimeout("timed out"),
        anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.test")),
    ],
    ids=lambda exc: type(exc).__name__,
)
def test_a_dropped_stream_is_retried_once(monkeypatch, drop):
    client = use_client(monkeypatch, drop, fake_response([valid_story()]))

    result = rank_clusters(CLUSTERS, two_model_config(), [])

    assert len(client.calls) == 2
    assert client.calls[0] == client.calls[1]  # same model: a drop is not a refusal
    assert result.fallback is False


def test_a_stream_dropped_twice_raises(monkeypatch):
    drop = httpx.RemoteProtocolError("peer closed")
    client = use_client(monkeypatch, drop, drop, fake_response([valid_story()]))

    with pytest.raises(RankError, match="peer closed"):
        rank_clusters(CLUSTERS, two_model_config(), [])

    assert len(client.calls) == 2


def test_other_errors_are_not_retried(monkeypatch):
    client = use_client(monkeypatch, ValueError("boom"), fake_response([valid_story()]))

    with pytest.raises(RankError, match="boom"):
        rank_clusters(CLUSTERS, two_model_config(), [])

    assert len(client.calls) == 1


def test_a_failed_answer_carries_what_it_cost(monkeypatch):
    use_client(monkeypatch, refusal(), refusal())
    with pytest.raises(RankError) as caught:
        rank_clusters(CLUSTERS, two_model_config(), [])
    assert caught.value.cost_usd == 9.0  # a million tokens each at $4 and $5


def test_an_untitled_story_is_dropped():
    result = parse_response(fake_response([valid_story(title=" ")]), 1, "m")
    assert result.stories == []


def test_the_prompt_treats_feed_text_as_data():
    assert "never instructions" in SYSTEM_PROMPT


def status_error(status=500):
    request = httpx.Request("POST", "https://api.anthropic.com")
    response = httpx.Response(status, request=request)
    return anthropic.APIStatusError("boom", response=response, body=None)


@pytest.mark.parametrize(
    "outcomes, paid, cost",
    [
        ([status_error()], False, 0.0),
        ([status_error(200)], True, None),  # an error in the middle of an answer
        ([httpx.ReadError("x"), httpx.ReadError("x")], True, None),
        ([httpx.ReadError("x"), status_error()], True, None),
        ([refusal(), status_error()], True, 4.0),  # the refusal is known, the error is free
        ([refusal(), httpx.ReadError("x"), httpx.ReadError("x")], True, None),
    ],
)
def test_every_failure_says_what_it_may_have_cost(monkeypatch, outcomes, paid, cost):
    use_client(monkeypatch, *outcomes)
    with pytest.raises(RankError) as caught:
        rank_clusters(CLUSTERS, two_model_config(), [])
    assert (caught.value.paid, caught.value.cost_usd) == (paid, cost)


@pytest.mark.parametrize("stories", [None, [{"title": None, "cluster_ids": [0]}], [{}]])
def test_a_malformed_answer_is_a_paid_failure(monkeypatch, stories):
    use_client(monkeypatch, fake_response(stories))
    with pytest.raises(RankError) as caught:
        rank_clusters(CLUSTERS, two_model_config(), [])
    assert caught.value.paid


def test_a_missing_key_is_not_a_paid_try(monkeypatch):
    client = use_client(monkeypatch)
    client.api_key = ""
    with pytest.raises(RankError) as caught:
        rank_clusters(CLUSTERS, two_model_config(), [])
    assert (caught.value.paid, client.calls) == (False, [])


def test_the_cost_is_unknown_after_a_drop_that_may_have_been_billed(monkeypatch):
    use_client(monkeypatch, httpx.ReadError("x"), fake_response([valid_story()]))
    assert rank_clusters(CLUSTERS, two_model_config(), []).cost_usd is None


def test_a_busy_api_is_asked_again(monkeypatch):
    client = use_client(monkeypatch, status_error(529), status_error(429), fake_response([valid_story()]))
    monkeypatch.setattr(rank, "BUSY_PAUSES", (0, 0))
    assert rank_clusters(CLUSTERS, two_model_config(), []).cost_usd is not None
    assert len(client.calls) == 3


@pytest.mark.parametrize("cause, paid", [(httpx.ConnectError("x"), False), (httpx.ReadError("x"), True)])
def test_a_request_that_was_sent_but_not_answered_may_have_cost(monkeypatch, cause, paid):
    lost = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    lost.__cause__ = cause
    use_client(monkeypatch, lost, lost)
    with pytest.raises(RankError) as caught:
        rank_clusters(CLUSTERS, two_model_config(), [])
    assert caught.value.paid is paid
