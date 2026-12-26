from collections.abc import Iterator

import pytest

from viu_media.core.config import AppConfig
from viu_media.core.exceptions import ProviderAPIError
from viu_media.libs.provider.anime.base import BaseAnimeProvider
from viu_media.libs.provider.anime.fallback import FallbackProvider, provider_order
from viu_media.libs.provider.anime.params import (
    AnimeParams,
    EpisodeStreamsParams,
    SearchParams,
)
from viu_media.libs.provider.anime.types import (
    Anime,
    AnimeEpisodes,
    EpisodeStream,
    PageInfo,
    ProviderName,
    SearchResult,
    SearchResults,
    Server,
)

HIANIME, ANIMEX = ProviderName.HIANIME, ProviderName.ANIMEX
TITLE = "So I'm a Spider, So What?"


class Fake(BaseAnimeProvider):
    HEADERS = {}

    def __init__(self, name, *, search="ok", streams="ok", title=TITLE):
        super().__init__(client=None)  # type: ignore[arg-type]
        self.name, self.mode_search, self.mode_streams, self.title = (
            name,
            search,
            streams,
            title,
        )
        self.calls: list[str] = []

    def search(self, params: SearchParams) -> SearchResults | None:
        self.calls.append("search")
        if self.mode_search == "error":
            raise ProviderAPIError(self.name, details="down")
        results = (
            []
            if self.mode_search == "empty"
            else [
                SearchResult(
                    id=f"{self.name}-1",
                    title=self.title,
                    episodes=AnimeEpisodes(sub=[]),
                )
            ]
        )
        return SearchResults(page_info=PageInfo(), results=results)

    def get(self, params: AnimeParams) -> Anime | None:
        self.calls.append(f"get {params.id}")
        return Anime(
            id=params.id, title=self.title, episodes=AnimeEpisodes(sub=["1", "2", "3"])
        )

    def episode_streams(self, params: EpisodeStreamsParams) -> Iterator[Server] | None:
        self.calls.append(f"streams {params.anime_id} {params.episode} {params.server}")
        if self.mode_streams == "error":
            raise ProviderAPIError(self.name, details="streams down")
        return iter(
            [
                Server(
                    name="megaplay",
                    links=[EpisodeStream(link=f"https://{self.name}/{params.episode}")],
                )
            ]
        )


def wrap(*fakes: Fake) -> tuple[FallbackProvider, list[str]]:
    by_name = {ProviderName(f.name): f for f in fakes}
    notes: list[str] = []
    return FallbackProvider(list(by_name), by_name.__getitem__, notes.append), notes


def test_uses_the_primary_while_it_works() -> None:
    primary, backup = Fake("hianime"), Fake("animex")
    provider, notes = wrap(primary, backup)
    results = provider.search(SearchParams(query="spider"))
    assert results is not None
    assert results.results[0].id == "hianime-1"
    assert backup.calls == [] and notes == []


@pytest.mark.parametrize(
    ("mode", "said"), [("error", "failed"), ("empty", "found nothing")]
)
def test_search_moves_on_and_later_calls_stay_with_that_provider(mode, said) -> None:
    primary, backup = Fake("hianime", search=mode), Fake("animex")
    provider, notes = wrap(primary, backup)
    results = provider.search(SearchParams(query="spider"))
    assert results is not None
    assert results.results[0].id == "animex-1"
    assert notes == [f"hianime {said}; showing results from animex."]

    provider.get(AnimeParams(id="animex-1", query="spider"))
    servers = list(
        provider.episode_streams(
            EpisodeStreamsParams(query="spider", anime_id="animex-1", episode="3")
        )
    )
    assert servers[0].links[0].link == "https://animex/3"
    assert primary.calls == ["search"]


def test_every_provider_failing_raises_the_error() -> None:
    provider, _ = wrap(Fake("hianime", search="error"), Fake("animex", search="error"))
    with pytest.raises(ProviderAPIError):
        provider.search(SearchParams(query="spider"))


def test_stream_failure_finds_the_same_episode_elsewhere() -> None:
    primary, backup = Fake("hianime", streams="error"), Fake("animex")
    provider, notes = wrap(primary, backup)
    provider.search(SearchParams(query="spider"))
    servers = list(
        provider.episode_streams(
            EpisodeStreamsParams(
                query="spider", anime_id="hianime-1", episode="3", server="zokoanime"
            )
        )
    )
    assert servers[0].links[0].link == "https://animex/3"
    # The other provider gets its own id, and no server name it doesn't know.
    assert backup.calls == ["search", "get animex-1", "streams animex-1 3 None"]
    assert notes == ["hianime couldn't play episode 3; using animex."]


def test_stream_fallback_ignores_a_different_show() -> None:
    primary = Fake("hianime", streams="error")
    backup = Fake("animex", title="Spider Riders")
    provider, _ = wrap(primary, backup)
    provider.search(SearchParams(query="spider"))
    with pytest.raises(ProviderAPIError):
        list(
            provider.episode_streams(
                EpisodeStreamsParams(query="spider", anime_id="hianime-1", episode="3")
            )
        )
    assert "get animex-1" not in backup.calls


def test_provider_order_and_setting_validation() -> None:
    assert provider_order(HIANIME, "hianime,animex") == [HIANIME, ANIMEX]
    assert provider_order(ANIMEX, " hianime , ") == [ANIMEX, HIANIME]
    assert provider_order(ANIMEX, "") == [ANIMEX]
    assert (
        AppConfig.model_validate(
            {"general": {"fallback_providers": "AnimeX, hianime"}}
        ).general.fallback_providers
        == "animex,hianime"
    )
    with pytest.raises(ValueError, match="Unknown provider"):
        AppConfig.model_validate({"general": {"fallback_providers": "hianime,anipub"}})


def test_factory_skips_the_wrapper_without_fallbacks() -> None:
    from viu_media.libs.provider.anime.provider import create_provider_with_fallback

    plain = create_provider_with_fallback(HIANIME, "")
    wrapped = create_provider_with_fallback(HIANIME, "animex")
    try:
        assert not isinstance(plain, FallbackProvider)
        assert isinstance(wrapped, FallbackProvider)
    finally:
        plain.client.close()
        wrapped.client.close()
