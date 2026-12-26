import pytest

from viu_media.libs.provider.anime.types import Subtitle
from viu_media.libs.provider.anime.utils.subtitles import (
    language_code,
    order_subtitles,
)

# What MegaPlay returns for "So I'm a Spider, So What?" episode 3.
MEGAPLAY = [
    Subtitle(url="https://s.example/ara-3.vtt", language="Arabic"),
    Subtitle(url="https://s.example/0f59dd4258e1622dfd3e8c.vtt", language="English"),
    Subtitle(url="https://s.example/fre-4.vtt", language="French (- Francais(France))"),
    Subtitle(url="https://s.example/spa-8.vtt", language="Spanish (- Espanol)"),
]


@pytest.mark.parametrize("preferred", ["eng", "en", "English", " ENG "])
def test_preferred_language_comes_first(preferred) -> None:
    ordered = order_subtitles(MEGAPLAY, preferred)
    assert [s.language for s in ordered][:2] == ["English", "Arabic"]


def test_fallback_order_and_stable_rest() -> None:
    ordered = order_subtitles(MEGAPLAY, "jpn,spa,fre")
    assert [(s.language or "").split()[0] for s in ordered] == [
        "Spanish",
        "French",
        "Arabic",
        "English",
    ]


def test_unknown_preference_keeps_the_server_order() -> None:
    assert order_subtitles(MEGAPLAY, "klingon") == MEGAPLAY
    assert order_subtitles(MEGAPLAY, "") == MEGAPLAY


def test_language_from_file_name_when_unlabelled() -> None:
    tracks = [
        Subtitle(url="https://s.example/ara-1.vtt"),
        Subtitle(url="https://s.example/eng-2.vtt"),
    ]
    assert order_subtitles(tracks, "eng")[0].url.endswith("eng-2.vtt")
    assert language_code(tracks[1]) == "eng"
    assert (
        language_code(Subtitle(url="https://s.example/x.vtt", language="Elvish"))
        is None
    )
