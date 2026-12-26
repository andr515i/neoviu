from unittest.mock import MagicMock, patch

import pytest

from viu_media.cli.service.player.ipc.mpv import MpvIPCPlayer, PlayerState
from viu_media.core.config.model import StreamConfig
from viu_media.libs.provider.anime.types import EpisodeStream, ProviderServer, Server

NEXT = {
    "type": "success",
    "target_episode": "4",
    "servers": {
        ProviderServer.MEGAPLAY: Server(
            name="megaplay",
            links=[EpisodeStream(link="https://mega/4", quality="1080")],
        )
    },
}


@pytest.fixture
def player() -> MpvIPCPlayer:
    config = StreamConfig(auto_next=True, quality="1080")
    player = MpvIPCPlayer(config)
    player.ipc_client = MagicMock()
    player.provider = MagicMock()
    player.anime = MagicMock()
    player.player_state = PlayerState(config, "spider", "3")
    player.player_state.total_time_secs = 1420
    return player


def time_pos(player: MpvIPCPlayer, seconds: float) -> None:
    player._handle_mpv_message(
        {"event": "property-change", "name": "time-pos", "data": seconds}
    )


def test_prefetch_starts_once_near_the_end(player: MpvIPCPlayer) -> None:
    with patch("viu_media.cli.service.player.ipc.mpv.threading.Thread") as thread:
        time_pos(player, 600)
        assert thread.call_count == 0
        time_pos(player, 1140)  # past 80%
        time_pos(player, 1200)
    assert thread.call_count == 1
    assert thread.call_args.kwargs["args"] == ("next", None, player._prefetch_queue)


def test_end_of_file_plays_the_prefetched_episode_at_once(player: MpvIPCPlayer) -> None:
    player._prefetch_for = "3"
    player._store_prefetch(NEXT)
    with patch.object(player, "_next_episode") as fetch_now:
        player._handle_mpv_message({"event": "end-file", "reason": "eof"})
    fetch_now.assert_not_called()
    assert player.player_state.episode == "4"
    assert player.ipc_client.send_command.call_args.args[0] == [
        "loadfile",
        "https://mega/4",
    ]


def test_prefetch_is_dropped_if_the_user_moved_on(player: MpvIPCPlayer) -> None:
    player._prefetch_for = "3"
    player.player_state.episode = "7"  # user jumped elsewhere meanwhile
    player._store_prefetch(NEXT)
    with patch.object(player, "_next_episode") as fetch_now:
        player._handle_mpv_message({"event": "end-file", "reason": "eof"})
    fetch_now.assert_called_once()


def test_failed_prefetch_falls_back_to_fetching_at_the_end(
    player: MpvIPCPlayer,
) -> None:
    player._prefetch_for = "3"
    player._store_prefetch({"type": "error", "message": "Already at the last episode."})
    with patch.object(player, "_next_episode") as fetch_now:
        player._handle_mpv_message({"event": "end-file", "reason": "eof"})
    fetch_now.assert_called_once()
