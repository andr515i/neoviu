"""Watch-history helpers shared by the `search` and `continue` commands."""

import logging
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from ...libs.media_api.types import MediaItem
    from ...libs.player.types import PlayerResult
    from ..interactive.session import Context

logger = logging.getLogger(__name__)

# How alike (0-100) a provider title and an AniList title must be to treat
# them as the same show.
MIN_TITLE_MATCH = 80


def find_media_item(ctx: "Context", title: str) -> Optional["MediaItem"]:
    """Find the AniList entry for a provider title, or None if unsure.

    Watch history and list syncing are keyed by AniList entries; the
    provider only knows the title.
    """
    from ...core.utils.fuzzy import fuzz
    from ...libs.media_api.params import MediaSearchParams

    try:
        result = ctx.media_api.search_media(MediaSearchParams(query=title, per_page=5))
    except Exception as e:
        logger.warning(f"Couldn't look up {title!r} on AniList: {e}")
        return None
    if not result or not result.media:
        return None

    wanted = title.lower()

    def score(item: "MediaItem") -> int:
        names = [item.title.english, item.title.romaji, *item.synonymns]
        return max(fuzz.ratio(wanted, name.lower()) for name in names if name)

    best = max(result.media, key=score)
    if score(best) < MIN_TITLE_MATCH:
        logger.info(f"No confident AniList match for {title!r}")
        return None
    return best


def record_watch(
    ctx: "Context", media_item: Optional["MediaItem"], result: Optional["PlayerResult"]
) -> None:
    """Save what was watched to local history (and sync it, if tracking)."""
    if not media_item or not result or not result.episode:
        return
    try:
        ctx.watch_history.track(media_item, result)
    except Exception as e:
        logger.error(f"Couldn't save watch history: {e}")
