"""Unit tests for title normalization and dedup clustering."""

import pytest

from sift.dedup import cluster_items, normalize_title, titles_similar
from sift.fetch import Item


def make_item(title: str, source: str = "Test Feed") -> Item:
    return Item(title=title, url=f"https://example.com/{hash(title)}", source=source,
                published=None, summary="")


def test_normalize_title_lowercases_and_strips_punctuation():
    # Arrange
    title = "OpenAI Releases GPT-5!!  (Official)"

    # Act
    normalized = normalize_title(title)

    # Assert
    assert normalized == "openai releases gpt 5 official"


def test_titles_similar_detects_near_duplicates():
    assert titles_similar(
        "Anthropic launches Claude Opus 4.8",
        "Anthropic Launches Claude Opus 4.8!",
    )


def test_titles_similar_rejects_unrelated_titles():
    assert not titles_similar(
        "Anthropic launches Claude Opus 4.8",
        "EU passes new AI safety regulation",
    )


def test_cluster_items_groups_duplicates_from_different_feeds():
    # Arrange
    items = [
        make_item("Anthropic launches Claude Opus 4.8", source="Feed A"),
        make_item("Anthropic Launches Claude Opus 4.8!", source="Feed B"),
        make_item("EU passes new AI safety regulation", source="Feed C"),
    ]

    # Act
    clusters = cluster_items(items)

    # Assert
    assert len(clusters) == 2
    assert len(clusters[0]) == 2
    assert {item.source for item in clusters[0]} == {"Feed A", "Feed B"}
    assert len(clusters[1]) == 1


def test_cluster_items_keeps_distinct_stories_separate():
    items = [
        make_item("Nvidia ships new GPU"),
        make_item("OpenAI raises funding round"),
        make_item("Meta releases open-source model"),
    ]

    clusters = cluster_items(items)

    assert len(clusters) == 3


def test_cluster_items_empty_input_returns_empty():
    assert cluster_items([]) == []


LONG_TITLE = (
    "A very long aggregator headline about how several research labs released new open "
    "models, benchmarks and tooling this week, including details on licensing, pricing, "
    "context windows and availability for developers everywhere"
)


@pytest.mark.parametrize(
    ("a", "b", "options", "expected"),
    [
        pytest.param(
            "meta ships llama 400", "meta ships llama 999", {}, True, id="ratio-0.850"
        ),
        pytest.param(
            "google ships gemma 400", "google ships gemma 9999", {}, False, id="ratio-0.844"
        ),
        pytest.param(
            "google ships gemma 400",
            "google ships gemma 9999",
            {"threshold": 0.8},
            True,
            id="caller-threshold",
        ),
        pytest.param(
            "NVIDIA SHIPS NEW GPU", "Nvidia--Ships--New--GPU", {}, True, id="both-normalized"
        ),
        pytest.param("OpenAI sues Apple", "Apple sues OpenAI", {}, False, id="word-order"),
        pytest.param(
            "人工知能の新モデル",
            "欧州の規制法案",
            {},
            False,
            id="non-latin",
        ),
        pytest.param(
            "人工知能の新モデル", "人工知能の新モデル!", {}, True, id="non-latin-punctuation"
        ),
        pytest.param("Café_au_lait wins", "café au lait wins", {}, True, id="accents-underscore"),
        pytest.param("दिल", "दाल", {}, False, id="hindi-vowel-marks"),
        pytest.param("ไก่", "ไข่", {}, False, id="thai"),
        pytest.param("Élection à Orléans", "E\u0301lection a\u0300 Orle\u0301ans", {}, True, id="decomposed"),
        pytest.param("ＧＰＴ－５ 登場", "GPT-5 登場", {}, True, id="full-width"),
        pytest.param("???", "!!!", {}, False, id="only-punctuation"),
        pytest.param(" ??? ", "???", {}, True, id="same-punctuation"),
        pytest.param(
            LONG_TITLE,
            LONG_TITLE.replace("very ", "").replace("several ", "many ").replace("new ", ""),
            {},
            True,
            id="over-200-chars",
        ),
    ],
)
def test_titles_similar_decides_by_normalized_ratio(a, b, options, expected):
    assert titles_similar(a, b, **options) is expected


@pytest.mark.parametrize(
    ("titles", "groups"),
    [
        pytest.param(
            [
                "Mistral opens a Paris lab",
                "Mistral opens a new Paris lab",
                "Mistral opens a new Paris robotics lab",  # close to the second only
                "Mistral opens a Paris lab",  # same headline again, must be kept
            ],
            [[0, 1, 3], [2]],
            id="no-drift-past-representative",
        ),
        pytest.param(
            [
                "Mistral opens a new research lab in Paris",
                "Mistral opens a new research lab in Paris for robots and drones",
                "Mistral opens a new research lab in Paris for robots",  # closer to the second
            ],
            [[0, 2], [1]],
            id="first-match-wins",
        ),
    ],
)
def test_cluster_items_matches_the_earliest_representative(titles, groups):
    # Arrange
    items = [make_item(title) for title in titles]

    # Act
    clusters = cluster_items(items)

    # Assert
    assert clusters == [[items[i] for i in group] for group in groups]
