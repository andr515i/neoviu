"""Order a server's subtitle tracks so the preferred language comes first.

Servers list tracks in their own order (MegaPlay puts Arabic first), and
players select the first one, so nviu sorts them by the stream.sub_lang
setting before handing them over.
"""

import re
from collections.abc import Sequence
from urllib.parse import urlsplit

from ..types import Subtitle

# ISO 639 codes (1 and 2 letter forms) → the English name sites use as a label.
LANGUAGES: dict[str, str] = {}
for _name, _codes in {
    "english": ("en", "eng"),
    "japanese": ("ja", "jpn"),
    "arabic": ("ar", "ara"),
    "french": ("fr", "fre", "fra"),
    "german": ("de", "ger", "deu"),
    "italian": ("it", "ita"),
    "portuguese": ("pt", "por"),
    "russian": ("ru", "rus"),
    "spanish": ("es", "spa"),
    "indonesian": ("id", "ind"),
    "malay": ("ms", "may", "msa"),
    "thai": ("th", "tha"),
    "vietnamese": ("vi", "vie"),
    "chinese": ("zh", "chi", "zho"),
    "korean": ("ko", "kor"),
    "turkish": ("tr", "tur"),
    "polish": ("pl", "pol"),
    "hindi": ("hi", "hin"),
}.items():
    LANGUAGES[_name] = _name
    for _code in _codes:
        LANGUAGES[_code] = _name

_CODE_FOR = {name: code for code, name in LANGUAGES.items() if len(code) == 3}


def language_of(subtitle: Subtitle) -> str | None:
    """The track's language as an English name, from its label or file name."""
    label = (subtitle.language or "").strip().casefold()
    if label:
        word = re.split(r"[\s(\-_,/]+", label, maxsplit=1)[0]
        if word in LANGUAGES:
            return LANGUAGES[word]
    # Fall back on file names such as "eng-2.vtt" or "en.vtt".
    name = urlsplit(subtitle.url).path.rsplit("/", 1)[-1].casefold()
    prefix = re.split(r"[-_.]", name, maxsplit=1)[0]
    return LANGUAGES.get(prefix)


def language_code(subtitle: Subtitle) -> str | None:
    """A three-letter code for the player's track list, when known."""
    language = language_of(subtitle)
    return _CODE_FOR.get(language) if language else None


def order_subtitles(subtitles: Sequence[Subtitle], preferred: str) -> list[Subtitle]:
    """Tracks in the preferred language first, the rest in their original order.

    preferred is a language code or name ("eng", "en", "english"), or a
    comma-separated list of them in order of preference.
    """
    wanted = []
    for part in preferred.split(","):
        part = part.strip().casefold()
        if part:
            wanted.append(LANGUAGES.get(part, part))

    def rank(subtitle: Subtitle) -> int:
        language = language_of(subtitle)
        return wanted.index(language) if language in wanted else len(wanted)

    return sorted(subtitles, key=rank)  # sorted() is stable


def preferred_subtitle_urls(subtitles: Sequence[Subtitle], preferred: str) -> list[str]:
    return [subtitle.url for subtitle in order_subtitles(subtitles, preferred)]
