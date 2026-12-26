from unittest.mock import MagicMock

from viu_media.cli.utils.watching import find_media_item


def item(english: str, romaji: str = "", synonyms: tuple[str, ...] = ()) -> MagicMock:
    media = MagicMock()
    media.title.english = english
    media.title.romaji = romaji
    media.synonymns = list(synonyms)
    return media


def ctx_returning(*media: MagicMock) -> MagicMock:
    ctx = MagicMock()
    ctx.media_api.search_media.return_value = MagicMock(media=list(media))
    return ctx


def test_picks_the_anilist_entry_matching_the_provider_title() -> None:
    spider = item("So I'm a Spider, So What?", "Kumo desu ga, Nani ka?")
    ctx = ctx_returning(item("Spider Riders"), spider)
    assert find_media_item(ctx, "So I'm a Spider, So What?") is spider


def test_matches_on_romaji_and_synonyms() -> None:
    spider = item("Unrelated", synonyms=("Kumo desu ga, Nani ka?",))
    assert find_media_item(ctx_returning(spider), "Kumo desu ga, Nani ka?") is spider


def test_returns_nothing_when_no_title_is_close_enough() -> None:
    assert find_media_item(ctx_returning(item("Naruto")), "Frieren") is None


def test_returns_nothing_when_anilist_fails() -> None:
    ctx = MagicMock()
    ctx.media_api.search_media.side_effect = ConnectionError("offline")
    assert find_media_item(ctx, "Frieren") is None
