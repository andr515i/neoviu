import pytest
from pydantic import ValidationError

from viu_media.core.config import AppConfig
from viu_media.libs.provider.anime.types import EpisodeStream


def test_preserves_nonstandard_upstream_video_height() -> None:
    stream = EpisodeStream.model_validate(
        {"link": "https://video.example/800.m3u8", "quality": "800"}
    )
    config = AppConfig.model_validate({"stream": {"quality": "800"}})
    assert stream.quality == "800"
    assert config.stream.quality == "800"
    assert AppConfig.model_validate(config.model_dump()).stream.quality == "800"


@pytest.mark.parametrize("quality", ["0", "-1", "best", "800p", ""])
def test_rejects_invalid_video_heights(quality: str) -> None:
    with pytest.raises(ValidationError):
        EpisodeStream.model_validate(
            {"link": "https://video.example/master.m3u8", "quality": quality}
        )
    with pytest.raises(ValidationError):
        AppConfig.model_validate({"stream": {"quality": quality}})


def _server(name: str, *qualities: str):
    from viu_media.libs.provider.anime.types import EpisodeStream, Server

    return Server(
        name=name,
        links=[EpisodeStream(link=f"https://{name}/{q}", quality=q) for q in qualities],
    )


def test_best_server_stops_at_the_first_with_the_preferred_quality() -> None:
    from viu_media.libs.provider.anime.utils.quality import best_server

    resolved: list[str] = []

    def servers():
        for server in (
            _server("zokoanime", "720"),
            _server("megaplay", "1080"),
            _server("third", "1080"),
        ):
            resolved.append(server.name)
            yield server

    chosen = best_server(servers(), "1080")
    assert chosen is not None and chosen.name == "megaplay"
    assert resolved == ["zokoanime", "megaplay"]


def test_best_server_falls_back_to_the_highest_quality() -> None:
    from viu_media.libs.provider.anime.utils.quality import best_server

    servers = [_server("a", "480"), _server("b", "720", "360"), _server("c")]
    chosen = best_server(servers, "1080")
    assert chosen is not None and chosen.name == "b"
    assert best_server([], "1080") is None
