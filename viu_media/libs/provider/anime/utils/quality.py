from collections.abc import Iterable, Sequence

from ..types import EpisodeStream, Server


def select_stream(links: Sequence[EpisodeStream], quality: str) -> EpisodeStream | None:
    for link in links:
        if link.quality == quality:
            return link
    return links[0] if links else None


def _height(link: EpisodeStream) -> int:
    try:
        return int(link.quality)
    except ValueError:
        return 0


def best_server(servers: Iterable[Server], quality: str) -> Server | None:
    """Pick the server to play when the user has no preferred server.

    Servers are tried in the provider's order. The first one offering the
    preferred quality wins, so later servers are only resolved when needed;
    otherwise the server with the highest quality on offer is used.
    """
    best: Server | None = None
    best_height = -1
    for server in servers:
        if not server.links:
            continue
        if any(link.quality == quality for link in server.links):
            return server
        height = max(_height(link) for link in server.links)
        if height > best_height:
            best, best_height = server, height
    return best
