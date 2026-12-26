import click

from ...core.config import AppConfig

EXAMPLES = """
\b
\b\bExamples:
  # resume the show you watched last
  nviu continue
\b
  # choose one of your recently watched shows
  nviu continue --pick
"""


@click.command(
    name="continue",
    help=(
        "Resume watching where you left off: the episode you stopped in, at the "
        "same position, or the next episode if you finished it."
    ),
    short_help="Resume your last show",
    epilog=EXAMPLES,
)
@click.option(
    "--pick",
    "-p",
    is_flag=True,
    help="Choose from your recently watched shows instead of the latest.",
)
@click.pass_obj
def continue_(config: AppConfig, pick: bool):
    from ...core.exceptions import ViuError
    from ...libs.provider.anime.params import AnimeParams, SearchParams
    from ..interactive.session import Context
    from ..utils.search import find_best_match_title
    from ..utils.watching import record_watch
    from .search import stream_anime

    ctx = Context(config)
    feedback = ctx.feedback

    recent = ctx.media_registry.get_recently_watched().media
    if not recent:
        raise ViuError(
            "Nothing to continue yet. Watch something first, e.g. "
            "nviu search -t <anime-title>"
        )

    media_item = recent[0]
    if pick:
        names = {_name(item): item for item in recent[:20]}
        choice = ctx.selector.choose("Continue watching", list(names))
        if not choice:
            raise ViuError("Nothing selected")
        media_item = names[choice]

    episode, start_time = ctx.watch_history.get_episode(media_item)
    if not episode:
        raise ViuError(f"Couldn't tell which episode of {_name(media_item)} is next")
    if media_item.episodes and float(episode) > media_item.episodes:
        feedback.success(f"You've finished {_name(media_item)} 🎉")
        return

    title = media_item.title.english or media_item.title.romaji or ""
    provider = ctx.provider
    with feedback.progress(f"Finding {title}"):
        results = provider.search(
            SearchParams(query=title, translation_type=config.stream.translation_type)
        )
    if not results or not results.results:
        raise ViuError(f"{config.general.provider.value} has no results for {title}")
    by_title = {result.title: result for result in results.results}
    match = by_title[
        find_best_match_title(by_title, config.general.provider, media_item)
    ]
    with feedback.progress(f"Fetching {match.title}"):
        anime = provider.get(AnimeParams(id=match.id, query=title))
    if not anime:
        raise ViuError(f"Failed to fetch {match.title}")

    available = getattr(anime.episodes, config.stream.translation_type)
    if not any(float(ep) == float(episode) for ep in available):
        raise ViuError(
            f"Episode {episode} of {_name(media_item)} isn't available yet "
            f"({config.stream.translation_type}: {len(available)} episodes)."
        )
    episode = next(ep for ep in available if float(ep) == float(episode))

    where = f" from {start_time}" if start_time else ""
    feedback.info(
        f"[green bold]Continuing:[/] {_name(media_item)} episode {episode}{where}"
    )
    result = stream_anime(
        config,
        provider,
        ctx.selector,
        feedback,
        anime,
        episode,
        title,
        media_item=media_item,
        start_time=start_time,
    )
    record_watch(ctx, media_item, result)


def _name(item) -> str:
    return item.title.english or item.title.romaji or f"AniList {item.id}"
