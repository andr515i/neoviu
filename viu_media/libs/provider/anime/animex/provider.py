"""animex.one: a catalogue with three stream hosts per episode.

animex answers plain JSON: a GraphQL catalogue search, then REST endpoints
for an anime's episodes, an episode's servers ("nero", "yuki", "sora") and
each server's HLS source, headers and subtitle tracks.
"""

import logging
from collections.abc import Iterator
from typing import Any
from urllib.parse import urljoin

from httpx import Client, HTTPError

from .....core.exceptions import (
    NoStreamsFoundError,
    ProviderError,
    ProviderParsingError,
)
from .....core.utils.networking import TIMEOUT
from ..base import BaseAnimeProvider
from ..extractors import _hls_links
from ..params import AnimeParams, EpisodeStreamsParams, SearchParams
from ..types import (
    Anime,
    AnimeEpisodeInfo,
    AnimeEpisodes,
    PageInfo,
    ProviderServer,
    SearchResult,
    SearchResults,
    Server,
    Subtitle,
)
from ..utils.debug import debug_provider
from .constants import GRAPHQL_URL, REQUEST_HEADERS, REST_URL, SEARCH_QUERY

logger = logging.getLogger(__name__)

SERVERS = {
    ProviderServer.NERO.value,
    ProviderServer.YUKI.value,
    ProviderServer.SORA.value,
}


class Animex(BaseAnimeProvider):
    HEADERS = REQUEST_HEADERS

    def __init__(self, client: Client) -> None:
        super().__init__(client)
        self._results: dict[str, SearchResult] = {}
        self._anime: dict[str, Anime] = {}

    def _rest(self, path: str, **params: Any) -> Any:
        response = self.client.get(
            f"{REST_URL}/{path}", params=params, timeout=TIMEOUT, follow_redirects=True
        )
        response.raise_for_status()
        return response.json()

    @debug_provider
    def search(self, params: SearchParams) -> SearchResults:
        query = params.query.strip()
        if not query:
            raise ProviderParsingError("animex", "Search requires a title.")
        response = self.client.post(
            GRAPHQL_URL,
            json={
                "query": SEARCH_QUERY,
                "variables": {
                    "query": query,
                    "limit": params.page_limit,
                    "includeAdult": params.allow_nsfw,
                },
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        items = (((payload or {}).get("data") or {}).get("catalogAnime") or {}).get(
            "items"
        ) or []
        results = []
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            english, romaji = item.get("titleEnglish"), item.get("titleRomaji")
            count = item.get("episodeCount") or 0
            result = SearchResult(
                id=str(item["id"]),
                title=english or romaji or str(item["id"]),
                other_titles=[t for t in (romaji, english) if t and t != english],
                episodes=AnimeEpisodes(sub=[str(n) for n in range(1, count + 1)]),
                media_type=item.get("format"),
            )
            results.append(result)
            self._results[result.id] = result
        return SearchResults(
            page_info=PageInfo(
                total=len(results), current_page=1, per_page=params.page_limit
            ),
            results=results,
        )

    @debug_provider
    def get(self, params: AnimeParams) -> Anime:
        if params.id not in self._results:
            self.search(SearchParams(query=params.query))
        episodes = self._rest("episodes", id=params.id)
        if not isinstance(episodes, list):
            raise ProviderParsingError("animex", "Invalid episode list.")
        sub, dub, info = [], [], []
        for episode in episodes:
            if not isinstance(episode, dict) or episode.get("number") is None:
                continue
            number = _episode_number(episode["number"])
            titles = episode.get("titles") or {}
            info.append(
                AnimeEpisodeInfo(
                    id=number,
                    episode=number,
                    title=titles.get("en") if isinstance(titles, dict) else None,
                    poster=episode.get("img"),
                )
            )
            # Older catalogue entries omit the flags; assume sub is there.
            if episode.get("hasSub", True):
                sub.append(number)
            if episode.get("hasDub"):
                dub.append(number)
        result = self._results.get(params.id)
        anime = Anime(
            id=params.id,
            title=result.title if result else params.query,
            episodes=AnimeEpisodes(sub=sub, dub=dub),
            episodes_info=info,
        )
        self._anime[params.id] = anime
        return anime

    @debug_provider
    def episode_streams(self, params: EpisodeStreamsParams) -> Iterator[Server]:
        anime = self._anime.get(params.anime_id) or self.get(
            AnimeParams(id=params.anime_id, query=params.query)
        )
        info = next(
            (
                item
                for item in anime.episodes_info or []
                if float(item.episode) == float(params.episode)
            ),
            None,
        )
        if info is None:
            raise NoStreamsFoundError("animex", params.query, params.episode)

        servers = self._rest("servers", id=params.anime_id, epNum=info.episode)
        key = "dubProviders" if params.translation_type == "dub" else "subProviders"
        offered = [
            entry
            for entry in (servers or {}).get(key) or []
            if isinstance(entry, dict) and entry.get("id") in SERVERS
        ]
        # The site's default host first, then the rest in its order.
        offered.sort(key=lambda entry: not entry.get("default"))
        preferred = params.server.casefold() if params.server else "top"

        found = False
        last_error: Exception | None = None
        for entry in offered:
            name = entry["id"]
            if preferred not in ("top", name):
                continue
            try:
                server = self._server(name, info, params)
            except (HTTPError, ProviderError, ValueError) as error:
                logger.warning(
                    "animex %s failed (%s); trying another host.",
                    name,
                    type(error).__name__,
                )
                last_error = error
                continue
            found = True
            yield server
        if not found:
            if last_error is not None:
                raise ProviderParsingError(
                    "animex", "All available streaming hosts failed to resolve."
                ) from last_error
            raise NoStreamsFoundError("animex", params.query, params.episode)

    def _server(
        self, name: str, info: AnimeEpisodeInfo, params: EpisodeStreamsParams
    ) -> Server:
        payload = self._rest(
            "sources",
            id=params.anime_id,
            epNum=info.episode,
            type=params.translation_type,
            providerId=name,
        )
        if not isinstance(payload, dict):
            raise ProviderParsingError("animex", "Invalid sources response.")
        if payload.get("error"):
            raise ProviderParsingError("animex", f"{name}: {payload['error']}")
        url = next(
            (
                source.get("url")
                for source in payload.get("sources") or []
                if isinstance(source, dict) and source.get("url")
            ),
            None,
        )
        if not url:
            raise ProviderParsingError("animex", f"{name} returned no source.")

        headers = {
            "User-Agent": self.client.headers["User-Agent"],
            **{
                str(k): str(v)
                for k, v in (payload.get("headers") or {}).items()
                if isinstance(v, str)
            },
        }
        links = _hls_links(self.client, url, headers, params, "animex")
        self._check_playable(links[0].link, headers, name)

        subtitles: list[Subtitle] = []
        if params.subtitles:
            for track in payload.get("tracks") or []:
                if not isinstance(track, dict):
                    continue
                if track.get("kind") not in (None, "captions", "subtitles"):
                    continue
                track_url = _fix_url(track.get("file") or track.get("url"))
                # Seek-preview sprites sometimes come without a "kind".
                if track_url and "thumbnails" not in track_url.rsplit("/", 1)[-1]:
                    subtitles.append(
                        Subtitle(
                            url=track_url,
                            language=track.get("label") or track.get("lang"),
                        )
                    )
        return Server(
            name=name,
            links=links,
            headers=headers,
            subtitles=subtitles,
            episode_title=info.title,
        )

    def _check_playable(self, playlist_url: str, headers: dict[str, str], name: str):
        """Fetch the first video segment, so a host that refuses segments is
        skipped here instead of failing inside mpv.

        The playlists can be fine while the segment CDN blocks non-browser
        clients (sora does this at times).
        """
        playlist = self.client.get(
            playlist_url, headers=headers, timeout=TIMEOUT, follow_redirects=True
        )
        playlist.raise_for_status()
        segment = next(
            (
                line.strip()
                for line in playlist.text.splitlines()
                if line.strip() and not line.startswith("#")
            ),
            None,
        )
        if segment is None:
            raise ProviderParsingError("animex", f"{name}'s playlist has no segments.")
        response = self.client.get(
            urljoin(str(playlist.url), segment),
            headers={**headers, "Range": "bytes=0-1"},
            timeout=TIMEOUT,
            follow_redirects=True,
        )
        if response.status_code >= 400:
            raise ProviderParsingError(
                "animex", f"{name} refuses video segments ({response.status_code})."
            )


def _episode_number(value: Any) -> str:
    number = float(value)
    return str(int(number)) if number.is_integer() else str(number)


def _fix_url(value: Any) -> str | None:
    """Return a usable subtitle URL; sora sends them as 'https:///host/...'."""
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    for scheme in ("https:///", "http:///"):
        if value.startswith(scheme):
            value = scheme[:-1] + value[len(scheme) :]
    if not value.startswith(("https://", "http://")):
        return None
    return value
