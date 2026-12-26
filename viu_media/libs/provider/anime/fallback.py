"""Try other providers when the configured one fails.

Anime sites break without warning. FallbackProvider wraps an ordered list
of providers: a search that fails or finds nothing moves on to the next
one, and so does an episode whose streams can't be resolved, by finding
the same anime on the next provider. Anime ids are provider-specific, so
the wrapper remembers which provider each id came from.
"""

import logging
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from typing import Optional

from httpx import HTTPError

from ....core.exceptions import NoStreamsFoundError, ProviderError
from .base import BaseAnimeProvider
from .params import AnimeParams, EpisodeStreamsParams, SearchParams
from .types import Anime, ProviderName, SearchResults, Server

logger = logging.getLogger(__name__)

FAILURES = (ProviderError, HTTPError, ValueError)
# How alike (0-100) two providers' titles must be to count as the same show.
MIN_TITLE_MATCH = 80

Notify = Callable[[str], None]


class FallbackProvider(BaseAnimeProvider):
    HEADERS = {}

    def __init__(
        self,
        names: Sequence[ProviderName],
        factory: Callable[[ProviderName], BaseAnimeProvider],
        notify: Optional[Notify] = None,
    ) -> None:
        if not names:
            raise ValueError("FallbackProvider needs at least one provider")
        self._names = list(dict.fromkeys(names))
        self._factory = factory
        self._providers: dict[ProviderName, BaseAnimeProvider] = {}
        self._owner: dict[str, ProviderName] = {}
        self._titles: dict[str, str] = {}
        self.notify: Notify = notify or (lambda message: None)
        super().__init__(self._provider(self._names[0]).client)

    @property
    def primary(self) -> ProviderName:
        return self._names[0]

    def _provider(self, name: ProviderName) -> BaseAnimeProvider:
        if name not in self._providers:
            self._providers[name] = self._factory(name)
        return self._providers[name]

    def _remember(self, name: ProviderName, results: SearchResults) -> None:
        for result in results.results:
            self._owner[result.id] = name
            self._titles[result.id] = result.title

    def search(self, params: SearchParams) -> SearchResults | None:
        last: SearchResults | None = None
        error: Exception | None = None
        for name in self._names:
            try:
                results = self._provider(name).search(params)
            except FAILURES as e:
                logger.warning(f"{name.value} search failed: {e}")
                error = e
                continue
            if results and results.results:
                self._remember(name, results)
                if name is not self.primary:
                    self.notify(
                        f"{self.primary.value} {'failed' if error else 'found nothing'}"
                        f"; showing results from {name.value}."
                    )
                return results
            last = results
        if error is not None and last is None:
            raise error
        return last

    def get(self, params: AnimeParams) -> Anime | None:
        name = self._owner.get(params.id, self.primary)
        anime = self._provider(name).get(params)
        if anime:
            self._owner[anime.id] = name
            self._titles.setdefault(anime.id, anime.title)
        return anime

    def episode_streams(self, params: EpisodeStreamsParams) -> Iterator[Server] | None:
        return self._episode_streams(params)

    def _episode_streams(self, params: EpisodeStreamsParams) -> Iterator[Server]:
        owner = self._owner.get(params.anime_id, self.primary)
        error: Exception | None = None
        yielded = False
        try:
            for server in self._provider(owner).episode_streams(params) or []:
                yielded = True
                yield server
            if yielded:
                return
        except FAILURES as e:
            if yielded:
                # Some servers already worked; let the caller use them.
                return
            logger.warning(f"{owner.value} streams failed: {e}")
            error = e

        title = self._titles.get(params.anime_id) or params.query
        for name in self._names:
            if name is owner:
                continue
            try:
                servers = self._streams_elsewhere(name, title, params)
            except FAILURES as e:
                logger.warning(f"{name.value} fallback failed: {e}")
                continue
            if servers:
                self.notify(
                    f"{owner.value} couldn't play episode {params.episode}; "
                    f"using {name.value}."
                )
                yield from servers
                return
        if error is not None:
            raise error
        raise NoStreamsFoundError(owner.value, params.query, params.episode)

    def _streams_elsewhere(
        self, name: ProviderName, title: str, params: EpisodeStreamsParams
    ) -> list[Server]:
        """Find the same anime on another provider and resolve the episode."""
        from ....core.utils.fuzzy import fuzz

        provider = self._provider(name)
        results = provider.search(
            SearchParams(query=title, translation_type=params.translation_type)
        )
        if not results or not results.results:
            return []

        def score(result) -> int:
            names = [result.title, *result.other_titles]
            return max(fuzz.ratio(title.lower(), n.lower()) for n in names if n)

        match = max(results.results, key=score)
        if score(match) < MIN_TITLE_MATCH:
            logger.info(f"{name.value} has no confident match for {title!r}")
            return []
        anime = provider.get(AnimeParams(id=match.id, query=title))
        if not anime:
            return []
        available = getattr(anime.episodes, params.translation_type, [])
        episode = next(
            (ep for ep in available if float(ep) == float(params.episode)), None
        )
        if episode is None:
            return []
        # The preferred server belongs to the first provider; don't carry it.
        return list(
            provider.episode_streams(
                replace(params, anime_id=anime.id, episode=episode, server=None)
            )
            or []
        )


def provider_order(primary: ProviderName, fallbacks: str) -> list[ProviderName]:
    """The configured provider first, then the fallbacks in their order."""
    names = [primary]
    for part in fallbacks.split(","):
        part = part.strip().lower()
        if part:
            names.append(ProviderName(part))
    return list(dict.fromkeys(names))
