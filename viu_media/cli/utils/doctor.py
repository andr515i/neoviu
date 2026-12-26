"""Health checks behind `nviu doctor`.

Each provider check walks the same path playback does (search, episode
list, streams) and then loads the first video segment, because a site can
answer every API call while its video host refuses to serve.
"""

import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin

from httpx import Client

from ...libs.provider.anime.base import BaseAnimeProvider
from ...libs.provider.anime.params import (
    AnimeParams,
    EpisodeStreamsParams,
    SearchParams,
)
from ...libs.provider.anime.types import ProviderName, Server

TIMEOUT = 15


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    seconds: float = 0.0
    required: bool = True


@dataclass
class ProviderReport:
    provider: ProviderName
    steps: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.steps) and all(step.ok for step in self.steps)


def check_tools() -> list[Check]:
    tools = [
        ("mpv", True, "plays streams"),
        ("fzf", False, "menus (the built-in selector works without it)"),
        ("ffmpeg", False, "downloads"),
        ("chafa", False, "image previews"),
    ]
    checks = []
    for tool, required, purpose in tools:
        path = shutil.which(tool)
        checks.append(
            Check(
                tool,
                bool(path),
                path or f"not installed (needed for {purpose})",
                required=required,
            )
        )
    return checks


def check_services() -> list[Check]:
    from ...libs.aniskip import fetch_skip_intervals, find_mal_id

    checks = []
    started = time.monotonic()
    mal_id = find_mal_id("So I'm a Spider, So What?")
    checks.append(
        Check(
            "AniList",
            mal_id is not None,
            "reachable" if mal_id else "no answer (history matching is off)",
            time.monotonic() - started,
            required=False,
        )
    )
    started = time.monotonic()
    intervals = fetch_skip_intervals(37984, "3")
    checks.append(
        Check(
            "AniSkip",
            bool(intervals),
            f"{len(intervals)} skip times for a test episode"
            if intervals
            else "no answer (auto-skip won't skip)",
            time.monotonic() - started,
            required=False,
        )
    )
    return checks


def check_provider(
    name: ProviderName,
    title: str,
    factory: Callable[[ProviderName], BaseAnimeProvider],
    translation_type: str = "sub",
) -> ProviderReport:
    report = ProviderReport(name)
    provider: Optional[BaseAnimeProvider] = None

    def step(label: str, action: Callable[[], tuple[bool, str]]) -> bool:
        started = time.monotonic()
        try:
            ok, detail = action()
        except Exception as e:  # report every failure, whatever its kind
            ok, detail = False, _describe(e)
        report.steps.append(Check(label, ok, detail, time.monotonic() - started))
        return ok

    try:
        provider = factory(name)
        state: dict = {}

        def search() -> tuple[bool, str]:
            results = provider.search(
                SearchParams(query=title, translation_type=translation_type)  # type: ignore[arg-type]
            )
            if not results or not results.results:
                return False, f"no results for {title!r}"
            state["result"] = results.results[0]
            return True, results.results[0].title

        def episodes() -> tuple[bool, str]:
            anime = provider.get(AnimeParams(id=state["result"].id, query=title))
            available = getattr(anime.episodes, translation_type, []) if anime else []
            if not anime or not available:
                return False, "no episodes listed"
            state["anime"], state["episode"] = anime, sorted(available, key=float)[0]
            return True, f"{len(available)} episodes"

        def streams() -> tuple[bool, str]:
            servers = list(
                provider.episode_streams(
                    EpisodeStreamsParams(
                        query=title,
                        anime_id=state["anime"].id,
                        episode=state["episode"],
                        translation_type=translation_type,  # type: ignore[arg-type]
                    )
                )
                or []
            )
            servers = [server for server in servers if server.links]
            if not servers:
                return False, "no playable servers"
            state["servers"] = servers
            best = max(_height(link.quality) for s in servers for link in s.links)
            names = ", ".join(server.name for server in servers)
            return True, f"{names} (up to {best}p)"

        def video() -> tuple[bool, str]:
            failures = []
            for server in state["servers"]:
                ok, detail = segment_loads(provider.client, server)
                if ok:
                    return True, f"{server.name}: {detail}"
                failures.append(f"{server.name}: {detail}")
            return False, "; ".join(failures)

        for label, action in (
            ("search", search),
            ("episodes", episodes),
            ("streams", streams),
            ("video", video),
        ):
            if not step(label, action):
                break
    except Exception as e:
        report.steps.append(Check("setup", False, _describe(e)))
    finally:
        if provider is not None:
            provider.client.close()
    return report


def segment_loads(client: Client, server: Server) -> tuple[bool, str]:
    """Load the start of the first video segment the way mpv would."""
    link = server.links[0].link
    headers = dict(server.headers)
    target = link
    if ".m3u8" in link or "mpegurl" in link or server.links[0].hls:
        playlist = client.get(link, headers=headers, timeout=TIMEOUT, follow_redirects=True)
        if playlist.status_code >= 400:
            return False, f"playlist refused ({playlist.status_code})"
        lines = [line.strip() for line in playlist.text.splitlines()]
        uris = [line for line in lines if line and not line.startswith("#")]
        if not uris:
            return False, "empty playlist"
        target = urljoin(str(playlist.url), uris[0])
        if any(line.startswith("#EXT-X-STREAM-INF") for line in lines):
            # A master playlist: follow its first variant to a segment.
            variant = client.get(target, headers=headers, timeout=TIMEOUT, follow_redirects=True)
            if variant.status_code >= 400:
                return False, f"variant playlist refused ({variant.status_code})"
            segments = [
                line.strip()
                for line in variant.text.splitlines()
                if line.strip() and not line.startswith("#")
            ]
            if not segments:
                return False, "empty variant playlist"
            target = urljoin(str(variant.url), segments[0])
    response = client.get(
        target,
        headers={**headers, "Range": "bytes=0-1"},
        timeout=TIMEOUT,
        follow_redirects=True,
    )
    if response.status_code >= 400:
        return False, f"video refused ({response.status_code})"
    return True, "video loads"


def _height(quality: str) -> int:
    try:
        return int(quality)
    except ValueError:
        return 0


def _describe(error: Exception) -> str:
    text = str(error).strip().replace("\n", " ")
    return f"{type(error).__name__}: {text}"[:160] if text else type(error).__name__
