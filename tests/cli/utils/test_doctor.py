import httpx
from pytest_httpx import HTTPXMock

from viu_media.cli.utils.doctor import check_provider, segment_loads
from viu_media.core.exceptions import ProviderAPIError
from viu_media.libs.provider.anime.base import BaseAnimeProvider
from viu_media.libs.provider.anime.types import (
    Anime,
    AnimeEpisodes,
    EpisodeStream,
    PageInfo,
    ProviderName,
    SearchResult,
    SearchResults,
    Server,
)

MASTER = "https://cdn.example/master.m3u8"


class Fake(BaseAnimeProvider):
    HEADERS = {}

    def __init__(self, fail_search=False):
        super().__init__(httpx.Client())
        self.fail_search = fail_search

    def search(self, params):
        if self.fail_search:
            raise ProviderAPIError("fake", details="down")
        return SearchResults(
            page_info=PageInfo(),
            results=[
                SearchResult(id="1", title="Show", episodes=AnimeEpisodes(sub=[]))
            ],
        )

    def get(self, params):
        return Anime(id="1", title="Show", episodes=AnimeEpisodes(sub=["2", "1"]))

    def episode_streams(self, params):
        assert params.episode == "1"
        return iter(
            [
                Server(
                    name="host",
                    links=[EpisodeStream(link=MASTER, quality="1080")],
                    headers={"Referer": "https://site/"},
                )
            ]
        )


def add_hls(httpx_mock: HTTPXMock, segment_status: int = 206) -> None:
    httpx_mock.add_response(
        url=MASTER,
        text="#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1,RESOLUTION=1920x1080\nv/index.m3u8\n",
    )
    httpx_mock.add_response(
        url="https://cdn.example/v/index.m3u8", text="#EXTM3U\n#EXTINF:4,\nseg0.ts\n"
    )
    httpx_mock.add_response(
        url="https://cdn.example/v/seg0.ts",
        status_code=segment_status,
        match_headers={"Referer": "https://site/", "Range": "bytes=0-1"},
    )


def test_a_working_provider_passes_every_step(httpx_mock: HTTPXMock) -> None:
    add_hls(httpx_mock)
    report = check_provider(ProviderName.HIANIME, "Show", lambda name: Fake())
    assert [(s.name, s.ok) for s in report.steps] == [
        ("search", True),
        ("episodes", True),
        ("streams", True),
        ("video", True),
    ]
    assert report.ok
    assert report.steps[2].detail == "host (up to 1080p)"


def test_refused_video_fails_the_provider(httpx_mock: HTTPXMock) -> None:
    add_hls(httpx_mock, segment_status=403)
    report = check_provider(ProviderName.HIANIME, "Show", lambda name: Fake())
    assert not report.ok
    assert report.steps[-1].detail == "host: video refused (403)"


def test_a_failing_step_stops_the_check() -> None:
    report = check_provider(
        ProviderName.HIANIME, "Show", lambda name: Fake(fail_search=True)
    )
    assert [s.name for s in report.steps] == ["search"]
    assert "ProviderAPIError" in report.steps[0].detail


def test_a_plain_file_link_is_loaded_directly(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(url="https://cdn.example/ep.mp4", status_code=206)
    server = Server(
        name="mp4", links=[EpisodeStream(link="https://cdn.example/ep.mp4")]
    )
    with httpx.Client() as client:
        assert segment_loads(client, server) == (True, "video loads")
