from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from viu_media.core.config import AppConfig
from viu_media.libs.player.types import PlayerResult
from viu_media.libs.provider.anime.types import (
    Anime,
    AnimeEpisodes,
    PageInfo,
    SearchResult,
    SearchResults,
)

TITLE = "So I'm a Spider, So What?"
EPISODES = [str(n) for n in range(1, 25)]


def make_provider() -> MagicMock:
    provider = MagicMock()
    provider.search.return_value = SearchResults(
        page_info=PageInfo(),
        results=[
            SearchResult(id="spider", title=TITLE, episodes=AnimeEpisodes(sub=[]))
        ],
    )
    provider.get.return_value = Anime(
        id="spider", title=TITLE, episodes=AnimeEpisodes(sub=EPISODES)
    )
    return provider


def media_item() -> MagicMock:
    item = MagicMock(id=116742, episodes=24)
    item.title.english = TITLE
    item.title.romaji = "Kumo desu ga, Nani ka?"
    return item


@pytest.fixture
def config() -> AppConfig:
    return AppConfig.model_validate({"general": {"auto_select_anime_result": True}})


def run_search(config, args, played_to):
    from viu_media.cli.commands.search import search

    item = media_item()
    results = iter(PlayerResult(episode=ep) for ep in played_to)
    with (
        patch(
            "viu_media.libs.provider.anime.provider.create_provider",
            return_value=make_provider(),
        ),
        patch("viu_media.libs.selectors.selector.create_selector"),
        patch(
            "viu_media.cli.commands.search.stream_anime",
            side_effect=lambda *a, **k: next(results),
        ) as stream,
        patch("viu_media.cli.utils.watching.find_media_item", return_value=item),
        patch("viu_media.cli.utils.watching.record_watch") as record,
    ):
        result = CliRunner().invoke(search, ["-t", TITLE, *args], obj=config)
    assert result.exit_code == 0, result.output
    return item, stream, record


def test_search_records_what_was_watched(config) -> None:
    item, stream, record = run_search(config, ["-r", "3"], ["3"])
    assert stream.call_args.kwargs["media_item"] is item
    assert record.call_args.args[1:] == (item, PlayerResult(episode="3"))


def test_search_range_skips_episodes_auto_next_already_played(config) -> None:
    # The player auto-advanced from 3 to 5 before the user closed it.
    _, stream, _ = run_search(config, ["-r", "3-7"], ["5", "7"])
    assert [call.args[5] for call in stream.call_args_list] == ["3", "6"]


def run_continue(config, recent, next_episode=("4", None), *args, choice=None):
    from viu_media.cli.commands.continue_ import continue_

    ctx = MagicMock()
    ctx.provider = make_provider()
    ctx.media_registry.get_recently_watched.return_value.media = recent
    ctx.watch_history.get_episode.return_value = next_episode
    ctx.selector.choose.return_value = choice
    with (
        patch("viu_media.cli.interactive.session.Context", return_value=ctx),
        patch(
            "viu_media.cli.commands.search.stream_anime",
            return_value=PlayerResult(episode="4"),
        ) as stream,
        patch("viu_media.cli.utils.watching.record_watch") as record,
    ):
        result = CliRunner().invoke(continue_, list(args), obj=config)
    return result, stream, record


def test_continue_resumes_the_saved_episode_and_position(config) -> None:
    item = media_item()
    result, stream, record = run_continue(config, [item], ("4", "00:10:31"))
    assert result.exit_code == 0, result.output
    assert stream.call_args.args[5] == "4"
    assert stream.call_args.kwargs == {"media_item": item, "start_time": "00:10:31"}
    assert record.call_args.args[1] is item


def test_continue_without_history_explains_what_to_do(config) -> None:
    result, stream, _ = run_continue(config, [])
    assert result.exit_code != 0
    assert "Nothing to continue yet" in str(result.exception)
    stream.assert_not_called()


def test_continue_after_the_last_episode_says_so(config) -> None:
    result, stream, _ = run_continue(config, [media_item()], ("25", None))
    assert result.exit_code == 0, result.output
    stream.assert_not_called()


def test_continue_pick_lets_you_choose_a_show(config) -> None:
    first, second = media_item(), media_item()
    second.title.english = "Frieren"
    result, stream, _ = run_continue(
        config, [first, second], ("4", None), "--pick", choice="Frieren"
    )
    assert result.exit_code == 0, result.output
    assert stream.call_args.kwargs["media_item"] is second
