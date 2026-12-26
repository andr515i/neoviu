import re

import pytest
from pytest_httpx import HTTPXMock

from viu_media.core.exceptions import NoStreamsFoundError, ProviderParsingError
from viu_media.libs.provider.anime.params import (
    AnimeParams,
    EpisodeStreamsParams,
    SearchParams,
)
from viu_media.libs.provider.anime.provider import create_provider
from viu_media.libs.provider.anime.types import ProviderName

GRAPHQL = "https://graphql.animex.one/graphql"
REST = "https://pp.animex.one/rest/api"
SHOW = "so-im-a-spider-so-what-8fa5x"
MASTER = "https://cdn.example/{name}/master.m3u8"
PLAYLIST = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=2000000,RESOLUTION=1920x1080
1080/index.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=1280x720
720/index.m3u8
"""
MEDIA = "#EXTM3U\n#EXTINF:4,\n//seg.example/{name}/000.jpg\n"


@pytest.fixture
def provider():
    provider = create_provider(ProviderName.ANIMEX)
    yield provider
    provider.client.close()


def add_catalogue(httpx_mock: HTTPXMock) -> None:
    httpx_mock.add_response(
        url=GRAPHQL,
        method="POST",
        json={
            "data": {
                "catalogAnime": {
                    "items": [
                        {
                            "id": SHOW,
                            "titleEnglish": "So I'm a Spider, So What?",
                            "titleRomaji": "Kumo desu ga, Nani ka?",
                            "format": "TV",
                            "episodeCount": 24,
                        }
                    ]
                }
            }
        },
    )
    httpx_mock.add_response(
        url=f"{REST}/episodes?id={SHOW}",
        json=[
            {"number": 1, "titles": {"en": "Reincarnation"}, "hasSub": True},
            {
                "number": 3,
                "titles": {"en": "Earth Wyrm"},
                "hasSub": True,
                "hasDub": True,
            },
        ],
    )


def add_server(httpx_mock: HTTPXMock, name: str, *, segment_status: int = 206):
    httpx_mock.add_response(
        url=f"{REST}/sources?id={SHOW}&epNum=3&type=sub&providerId={name}",
        json={
            "sources": [{"url": MASTER.format(name=name), "quality": "auto"}],
            "headers": {"Referer": f"https://{name}.example/"},
            "tracks": [
                {
                    "file": f"https:///subs.example/{name}/en.vtt",
                    "label": "English",
                    "kind": "captions",
                },
                {"file": "https://subs.example/thumbs.vtt", "kind": "thumbnails"},
            ],
        },
    )
    httpx_mock.add_response(url=MASTER.format(name=name), text=PLAYLIST)
    httpx_mock.add_response(
        url=f"https://cdn.example/{name}/1080/index.m3u8",
        text=MEDIA.format(name=name),
    )
    httpx_mock.add_response(
        url=f"https://seg.example/{name}/000.jpg",
        status_code=segment_status,
        match_headers={"Range": "bytes=0-1", "Referer": f"https://{name}.example/"},
    )


def add_servers_list(httpx_mock: HTTPXMock, *names: str, default: str) -> None:
    httpx_mock.add_response(
        url=f"{REST}/servers?id={SHOW}&epNum=3",
        json={
            "subProviders": [{"id": n, "default": n == default} for n in names],
            "dubProviders": [],
        },
    )


def test_search_and_episodes(provider, httpx_mock: HTTPXMock) -> None:
    add_catalogue(httpx_mock)
    results = provider.search(SearchParams(query="spider"))
    assert [(r.id, r.title, r.other_titles) for r in results.results] == [
        (SHOW, "So I'm a Spider, So What?", ["Kumo desu ga, Nani ka?"])
    ]
    anime = provider.get(AnimeParams(id=SHOW, query="spider"))
    assert anime.title == "So I'm a Spider, So What?"
    assert anime.episodes.sub == ["1", "3"]
    assert anime.episodes.dub == ["3"]
    assert [info.title for info in anime.episodes_info] == [
        "Reincarnation",
        "Earth Wyrm",
    ]


def test_streams_default_host_first_with_headers_and_fixed_subtitles(
    provider, httpx_mock: HTTPXMock
) -> None:
    add_catalogue(httpx_mock)
    add_servers_list(httpx_mock, "yuki", "nero", default="nero")
    add_server(httpx_mock, "nero")
    add_server(httpx_mock, "yuki")
    provider.search(SearchParams(query="spider"))
    servers = list(
        provider.episode_streams(
            EpisodeStreamsParams(query="spider", anime_id=SHOW, episode="3")
        )
    )
    assert [s.name for s in servers] == ["nero", "yuki"]
    nero = servers[0]
    assert [link.quality for link in nero.links] == ["1080", "720"]
    assert nero.headers["Referer"] == "https://nero.example/"
    assert "User-Agent" in nero.headers
    assert [sub.url for sub in nero.subtitles] == ["https://subs.example/nero/en.vtt"]
    assert nero.episode_title == "Earth Wyrm"


def test_a_host_that_refuses_segments_is_skipped(
    provider, httpx_mock: HTTPXMock
) -> None:
    add_catalogue(httpx_mock)
    add_servers_list(httpx_mock, "sora", "yuki", default="sora")
    add_server(httpx_mock, "sora", segment_status=403)
    add_server(httpx_mock, "yuki")
    provider.search(SearchParams(query="spider"))
    servers = list(
        provider.episode_streams(
            EpisodeStreamsParams(query="spider", anime_id=SHOW, episode="3")
        )
    )
    assert [s.name for s in servers] == ["yuki"]


def test_all_hosts_failing_is_an_error(provider, httpx_mock: HTTPXMock) -> None:
    add_catalogue(httpx_mock)
    add_servers_list(httpx_mock, "sora", default="sora")
    add_server(httpx_mock, "sora", segment_status=403)
    provider.search(SearchParams(query="spider"))
    with pytest.raises(ProviderParsingError, match="All available streaming hosts"):
        list(
            provider.episode_streams(
                EpisodeStreamsParams(query="spider", anime_id=SHOW, episode="3")
            )
        )


def test_unknown_episode_has_no_streams(provider, httpx_mock: HTTPXMock) -> None:
    add_catalogue(httpx_mock)
    provider.search(SearchParams(query="spider"))
    with pytest.raises(NoStreamsFoundError):
        list(
            provider.episode_streams(
                EpisodeStreamsParams(query="spider", anime_id=SHOW, episode="99")
            )
        )


def test_preferred_server_is_the_only_one_tried(
    provider, httpx_mock: HTTPXMock
) -> None:
    add_catalogue(httpx_mock)
    add_servers_list(httpx_mock, "nero", "yuki", default="nero")
    add_server(httpx_mock, "yuki")
    provider.search(SearchParams(query="spider"))
    servers = list(
        provider.episode_streams(
            EpisodeStreamsParams(
                query="spider", anime_id=SHOW, episode="3", server="yuki"
            )
        )
    )
    assert [s.name for s in servers] == ["yuki"]
    assert not any(
        re.search("providerId=nero", str(r.url)) for r in httpx_mock.get_requests()
    )
