from unittest.mock import MagicMock, patch

import pytest

from viu_media.cli.service.player.ipc.mpv import MpvIPCPlayer
from viu_media.core.config.model import StreamConfig


@pytest.fixture
def player() -> MpvIPCPlayer:
    return MpvIPCPlayer(StreamConfig(auto_next=True))


def test_auto_next_waits_for_the_episode_to_end(player: MpvIPCPlayer) -> None:
    with patch.object(player, "_next_episode") as next_episode:
        player._handle_mpv_message(
            {"event": "property-change", "name": "percent-pos", "data": 95.0}
        )
        next_episode.assert_not_called()

        player._handle_mpv_message({"event": "end-file", "reason": "eof"})
        next_episode.assert_called_once()


@pytest.mark.parametrize("reason", ["stop", "quit", "error"])
def test_auto_next_ignores_files_that_did_not_finish(
    player: MpvIPCPlayer, reason: str
) -> None:
    with patch.object(player, "_next_episode") as next_episode:
        player._handle_mpv_message({"event": "end-file", "reason": reason})
    next_episode.assert_not_called()


def test_auto_next_off_stays_on_the_episode() -> None:
    player = MpvIPCPlayer(StreamConfig(auto_next=False))
    with patch.object(player, "_next_episode") as next_episode:
        player._handle_mpv_message({"event": "end-file", "reason": "eof"})
    next_episode.assert_not_called()


def test_next_episode_uses_the_preferred_quality_and_its_servers_headers() -> None:
    from viu_media.cli.service.player.ipc.mpv import PlayerState
    from viu_media.libs.provider.anime.types import (
        EpisodeStream,
        ProviderServer,
        Server,
    )

    config = StreamConfig(quality="1080")
    player = MpvIPCPlayer(config)
    player.ipc_client = MagicMock()
    player.player_state = PlayerState(config, "spider", "3")
    player._handle_fetch_result(
        {
            "type": "success",
            "target_episode": "4",
            "servers": {
                ProviderServer.ZOKOANIME: Server(
                    name="zokoanime",
                    links=[EpisodeStream(link="https://zoko/720", quality="720")],
                    headers={"Referer": "https://zokoanime.video/"},
                ),
                ProviderServer.MEGAPLAY: Server(
                    name="megaplay",
                    links=[
                        EpisodeStream(link="https://mega/1080", quality="1080"),
                        EpisodeStream(link="https://mega/720", quality="720"),
                    ],
                    headers={"Referer": "https://megaplay.buzz/"},
                ),
            },
        }
    )
    commands = [call.args[0] for call in player.ipc_client.send_command.call_args_list]
    assert [
        "set_property",
        "http-header-fields",
        ["Referer: https://megaplay.buzz/"],
    ] in commands
    assert commands[-1] == ["loadfile", "https://mega/1080"]
