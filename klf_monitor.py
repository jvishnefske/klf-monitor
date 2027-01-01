"""Public session display for Kansas Linux Fest.

The window layout lives in MainWindow.ui and is loaded at run time; the
schedule is read by klf_schedule.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QFile, QIODevice, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

from klf_schedule import (
    LATEST_START,
    SESSION_GRACE_SECONDS,
    ScheduleError,
    Session,
    Talk,
    drop_finished,
    load_schedule,
    parse_schedule,
)

__all__ = [
    "LATEST_START",
    "SESSION_GRACE_SECONDS",
    "Monitor",
    "ScheduleError",
    "Session",
    "Talk",
    "drop_finished",
    "image_files",
    "load_schedule",
    "load_window",
    "main",
    "parse_schedule",
]

HERE = Path(__file__).resolve().parent
ROOMS = ("200", "201", "208")
# The sponsor logo changes every this many seconds.
LOGO_PERIOD_SECONDS = 4
TICK_MILLISECONDS = 1000
EMPTY_TITLE = "<html>&nbsp;<br/>&nbsp;</html>"
EMPTY_SPEAKER = "<html>&nbsp;</html>"


def image_files(folder: Path) -> list[Path]:
    """The logo images, in name order (subfolders such as src/ are skipped)."""
    return sorted(p for p in folder.iterdir() if p.is_file())


def load_window(ui_file: Path) -> QMainWindow:
    device = QFile(str(ui_file))
    if not device.open(QIODevice.OpenModeFlag.ReadOnly):
        raise OSError(f"can't open {ui_file}")
    try:
        return QUiLoader().load(device)
    except RuntimeError as error:
        raise OSError(f"can't load {ui_file}: {error}") from error
    finally:
        device.close()


class Monitor:
    """Updates the clock, the next session and the logo once a second."""

    def __init__(
        self,
        window: QMainWindow,
        sessions: list[Session],
        logos: Sequence[QPixmap],
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.window = window
        self.sessions = sessions
        self.logos = list(logos)
        self.clock = clock
        self.labels = {
            room: (self._label(f"room{room}title"), self._label(f"room{room}speaker"))
            for room in ROOMS
        }
        self.timer = QTimer(window)
        self.timer.timeout.connect(self.tick)

    def _label(self, name: str) -> QLabel:
        label = self.window.findChild(QLabel, name)
        if label is None:
            raise LookupError(f"the window has no label named {name}")
        return label

    def start(self) -> None:
        self.timer.start(TICK_MILLISECONDS)

    def tick(self) -> None:
        now_float = self.clock()
        now = int(now_float)
        self._label("clock").setText(
            time.strftime("%H:%M:%S", time.localtime(now_float))
        )
        drop_finished(self.sessions, now)
        if self.sessions:
            self._show(self.sessions[0], now)
        if self.logos and now % LOGO_PERIOD_SECONDS == 0:
            self.logos.append(self.logos.pop(0))
            self._label("logo").setPixmap(self.logos[0])

    def _show(self, session: Session, now: int) -> None:
        minutes_left = int((session.start - now) / 60)
        self._label("nextSession").setText(f"Next session in {minutes_left}m")
        for room, (title, speaker) in self.labels.items():
            talk = session.rooms.get(room)
            title.setText(talk.title if talk else EMPTY_TITLE)
            speaker.setText(talk.speaker if talk else EMPTY_SPEAKER)


def main(argv: list[str] | None = None, base: Path = HERE) -> int:
    app = QApplication.instance() or QApplication(sys.argv if argv is None else argv)
    window = load_window(base / "MainWindow.ui")
    sessions = load_schedule(base / "schedule.tab")
    for session in sessions:
        print(session.describe())
    logos = [QPixmap(str(path)) for path in image_files(base / "images")]
    monitor = Monitor(window, sessions, logos)
    monitor.start()
    window.show()
    return app.exec()
