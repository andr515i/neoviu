import doctest

import pytest

from viu_media.cli.utils import parser
from viu_media.cli.utils.parser import parse_episode_range

EPISODES = [str(n) for n in range(1, 25)]


def episodes(text: str | None, available: list[str] = EPISODES) -> list[str]:
    return list(parse_episode_range(text, available))


def test_docstring_examples() -> None:
    assert doctest.testmod(parser).failed == 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3", ["3"]),
        ("3-5", ["3", "4", "5"]),
        ("3:5", ["3", "4", "5"]),
        ("22-", ["22", "23", "24"]),
        ("22:", ["22", "23", "24"]),
        (":2", ["1", "2"]),
        ("-2", ["23", "24"]),
        ("1:9:4", ["1", "5", "9"]),
        ("1, 3-4, 3", ["1", "3", "4"]),
        (" 7 ", ["7"]),
    ],
)
def test_ranges_use_episode_numbers(text: str, expected: list[str]) -> None:
    assert episodes(text) == expected


def test_no_range_or_colon_selects_everything() -> None:
    assert episodes(None) == EPISODES
    assert episodes(":") == EPISODES


def test_fractional_and_unsorted_episodes() -> None:
    available = ["2", "1", "12.5", "13", "12"]
    assert episodes("12-13", available) == ["12", "12.5", "13"]
    assert episodes("12.5", available) == ["12.5"]
    assert episodes(":", available) == ["1", "2", "12", "12.5", "13"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("30", "No available episode matches '30'. Available: 1–24 (24 episodes)."),
        ("abc", "'abc' is not an episode number"),
        ("1:2:3:4", "too many ':'"),
        ("1:5:0", "the step must be"),
        ("-0", "whole number of latest episodes"),
        ("1,,2", "empty part"),
    ],
)
def test_invalid_ranges_explain_themselves(text: str, message: str) -> None:
    with pytest.raises(
        ValueError, match=message.replace("(", r"\(").replace(")", r"\)")
    ):
        episodes(text)
