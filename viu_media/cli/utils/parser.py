"""Episode range parsing utilities for nviu CLI commands."""

from typing import Iterator

RANGE_HELP = (
    "Episodes by number: '3', '3-5' or '3:5' (inclusive), '3-' or '3:' (3 "
    "onwards), ':5', ':' (all), '1:12:2' (every 2nd), '-1' (latest), '-3' "
    "(latest 3). Combine with commas: '1,4-6'."
)


def parse_episode_range(
    episode_range_str: str | None, available_episodes: list[str]
) -> Iterator[str]:
    """Select episodes by episode number.

    Ranges are inclusive and use the episode numbers the provider lists,
    not positions in that list:

    >>> episodes = [str(n) for n in range(1, 11)]
    >>> list(parse_episode_range("3", episodes))
    ['3']
    >>> list(parse_episode_range("3-5", episodes))
    ['3', '4', '5']
    >>> list(parse_episode_range("8:", episodes))
    ['8', '9', '10']
    >>> list(parse_episode_range("1:7:3", episodes))
    ['1', '4', '7']
    >>> list(parse_episode_range("-2", episodes))
    ['9', '10']
    >>> list(parse_episode_range("1,4-5", episodes))
    ['1', '4', '5']

    Raises:
        ValueError: If the range is malformed or selects no episode.
    """
    episodes = sorted(available_episodes, key=float)
    if not episode_range_str or not episode_range_str.strip():
        return iter(episodes)

    selected: list[str] = []
    for part in episode_range_str.split(","):
        for episode in _select(part.strip(), episodes, episode_range_str):
            if episode not in selected:
                selected.append(episode)
    if not selected:
        raise ValueError(
            f"No available episode matches '{episode_range_str}'. "
            f"Available: {_describe(episodes)}."
        )
    return iter(selected)


def _select(part: str, episodes: list[str], whole: str) -> list[str]:
    def number(text: str) -> float:
        try:
            return float(text)
        except ValueError:
            raise ValueError(
                f"Invalid episode range '{whole}': '{text}' is not an episode number. "
                + RANGE_HELP
            ) from None

    if not part:
        raise ValueError(f"Invalid episode range '{whole}': empty part. " + RANGE_HELP)

    # '-N': the latest N episodes.
    if part.startswith("-"):
        count = number(part[1:])
        if not count.is_integer() or count < 1:
            raise ValueError(
                f"Invalid episode range '{whole}': '{part}' must be a whole "
                "number of latest episodes."
            )
        return episodes[-int(count) :]

    step = 1
    if ":" in part:
        pieces = part.split(":")
        if len(pieces) > 3:
            raise ValueError(
                f"Invalid episode range '{whole}': too many ':'. " + RANGE_HELP
            )
        start_text, end_text = pieces[0], pieces[1]
        if len(pieces) == 3:
            step_value = number(pieces[2])
            if not step_value.is_integer() or step_value < 1:
                raise ValueError(
                    f"Invalid episode range '{whole}': the step must be a whole "
                    "number of 1 or more."
                )
            step = int(step_value)
    elif "-" in part:
        start_text, end_text = part.split("-", 1)
    else:
        target = number(part)
        return [episode for episode in episodes if float(episode) == target]

    start = number(start_text) if start_text else float("-inf")
    end = number(end_text) if end_text else float("inf")
    in_range = [episode for episode in episodes if start <= float(episode) <= end]
    return in_range[::step]


def _describe(episodes: list[str]) -> str:
    if not episodes:
        return "none"
    if len(episodes) <= 6:
        return ", ".join(episodes)
    return f"{episodes[0]}–{episodes[-1]} ({len(episodes)} episodes)"
