"""The talk schedule: a tab-separated file of Unix time, room, title, speaker.

Lines that start with ``#`` are comments. This module has no Qt dependency, so
the fuzz harness can exercise it on its own.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

# A session stays on screen until this long after it starts.
SESSION_GRACE_SECONDS = 11 * 60
# 9999-12-30T23:59:59Z: a day short of the last second a datetime can hold,
# so the start still shows in any local time zone.
LATEST_START = 253_402_214_399


class ScheduleError(ValueError):
    """A schedule line that can't be read."""


@dataclass(frozen=True)
class Talk:
    title: str
    speaker: str


@dataclass(frozen=True)
class Session:
    start: int
    rooms: dict[str, Talk] = field(default_factory=dict)

    def describe(self) -> str:
        when = datetime.datetime.fromtimestamp(self.start).strftime("%Y-%m-%d %H:%M:%S")
        lines = [f"Session check: {when}"]
        lines += [
            f"\t{room}\t{talk.title}\t{talk.speaker}"
            for room, talk in self.rooms.items()
        ]
        return "\n".join(lines)


def _unix_time(text: str) -> int | None:
    """Whole seconds since 1970, written in ASCII digits, up to LATEST_START."""
    if not (text.isascii() and text.isdigit()):
        return None
    value = int(text)
    return value if value <= LATEST_START else None


def parse_schedule(lines: Iterable[str]) -> list[Session]:
    """Group schedule lines by start time, earliest first."""
    by_start: dict[int, dict[str, Talk]] = {}
    for number, line in enumerate(lines, start=1):
        text = line.strip()
        if not text or line.startswith("#"):
            continue
        parts = text.split("\t")
        if len(parts) != 4:
            raise ScheduleError(
                f"line {number}: expected time, room, title and speaker"
            )
        start_text, room, title, speaker = parts
        start = _unix_time(start_text)
        if start is None:
            raise ScheduleError(f"line {number}: {start_text!r} is not a Unix time")
        by_start.setdefault(start, {})[room] = Talk(title, speaker)
    return [Session(start, by_start[start]) for start in sorted(by_start)]


def load_schedule(path: Path) -> list[Session]:
    with path.open(encoding="utf-8") as schedule:
        return parse_schedule(schedule)


def drop_finished(sessions: list[Session], now: int) -> None:
    """Remove sessions that started more than the grace period ago."""
    while sessions and now - SESSION_GRACE_SECONDS > sessions[0].start:
        sessions.pop(0)
