import runpy
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

import klf_monitor as km

REPO = Path(km.__file__).resolve().parent


def schedule(*rows):
    return ["\t" + "\t".join(str(field) for field in row) + "\n" for row in rows]


# --- schedule parsing -------------------------------------------------------


def test_parse_groups_rooms_by_start_and_sorts_by_time():
    sessions = km.parse_schedule(
        ["# header\n", "\n"]
        + schedule(
            (200, "208", "Late", "C"),
            (100, "200", "First", "A"),
            (100, "201", "Second", "B"),
        )
    )
    assert [s.start for s in sessions] == [100, 200]
    assert sessions[0].rooms == {
        "200": km.Talk("First", "A"),
        "201": km.Talk("Second", "B"),
    }
    assert sessions[1].rooms == {"208": km.Talk("Late", "C")}


def test_parse_keeps_markup_in_titles():
    (session,) = km.parse_schedule(
        schedule((5, "200", "<b>Keynote</b><br/>Talk", 'Jon "Maddog" Hall'))
    )
    assert session.rooms["200"] == km.Talk(
        "<b>Keynote</b><br/>Talk", 'Jon "Maddog" Hall'
    )


def test_parse_later_line_for_same_room_and_time_wins():
    (session,) = km.parse_schedule(
        schedule((5, "200", "Old", "X"), (5, "200", "New", "Y"))
    )
    assert session.rooms["200"] == km.Talk("New", "Y")


@pytest.mark.parametrize(
    "line, message",
    [
        ("\t5\t200\tonly a title\n", "line 1: expected time, room, title and speaker"),
        ("\t5\t200\ta\tb\textra\n", "line 1: expected time, room, title and speaker"),
        ("\tsoon\t200\ta\tb\n", "line 1: 'soon' is not a Unix time"),
        ("\t-5\t200\ta\tb\n", "line 1: '-5' is not a Unix time"),
        ("\t1_000\t200\ta\tb\n", "line 1: '1_000' is not a Unix time"),
        ("\t\u0661\u0662\t200\ta\tb\n", "line 1: '\u0661\u0662' is not a Unix time"),
        ("\t253402214400\t200\ta\tb\n", "line 1: '253402214400' is not a Unix time"),
    ],
)
def test_parse_rejects_malformed_lines(line, message):
    with pytest.raises(km.ScheduleError) as error:
        km.parse_schedule([line])
    assert str(error.value) == message


def test_parse_accepts_the_latest_start_a_clock_can_show():
    (session,) = km.parse_schedule(schedule((253402214399, "200", "a", "b")))
    assert session.start == 253402214399


@pytest.mark.parametrize("zone", ["Pacific/Kiritimati", "Etc/GMT+12", "UTC"])
def test_the_latest_start_shows_in_any_time_zone(monkeypatch, zone):
    monkeypatch.setenv("TZ", zone)
    time.tzset()
    try:
        assert km.Session(km.LATEST_START).describe().startswith("Session check: 99")
    finally:
        monkeypatch.undo()
        time.tzset()


def test_parse_reports_the_line_number():
    lines = ["# a\n", *schedule((1, "200", "a", "b")), "\tx\t200\ta\tb\n"]
    with pytest.raises(km.ScheduleError, match="^line 3: "):
        km.parse_schedule(lines)


def test_the_shipped_schedule_loads():
    sessions = km.load_schedule(REPO / "schedule.tab")
    assert sum(len(s.rooms) for s in sessions) == 33
    assert [s.start for s in sessions] == sorted(s.start for s in sessions)
    assert sessions[0].rooms == {"200": km.Talk("The Internet's Own Boy", "(movie)")}


def test_describe_lists_each_room(monkeypatch):
    session = km.Session(0, {"200": km.Talk("T", "S")})
    when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(0))
    assert session.describe() == f"Session check: {when}\n\t200\tT\tS"


# --- finished sessions ------------------------------------------------------


def test_drop_finished_keeps_a_session_for_the_grace_period():
    sessions = [km.Session(1000), km.Session(5000)]
    km.drop_finished(sessions, 1000 + km.SESSION_GRACE_SECONDS)
    assert [s.start for s in sessions] == [1000, 5000]
    km.drop_finished(sessions, 1000 + km.SESSION_GRACE_SECONDS + 1)
    assert [s.start for s in sessions] == [5000]


def test_drop_finished_can_empty_the_list():
    sessions = [km.Session(1), km.Session(2)]
    km.drop_finished(sessions, 10_000)
    assert sessions == []


# --- images -----------------------------------------------------------------


def test_image_files_are_sorted_and_skip_folders(tmp_path):
    for name in ("b.png", "a.png"):
        (tmp_path / name).write_bytes(b"")
    (tmp_path / "src").mkdir()
    assert [p.name for p in km.image_files(tmp_path)] == ["a.png", "b.png"]


def test_the_shipped_logos_are_found():
    names = [p.name for p in km.image_files(REPO / "images")]
    assert "klf-280.png" in names
    assert all(name.endswith(".png") for name in names)


# --- window -----------------------------------------------------------------


def test_load_window_builds_the_designed_labels(qapp):
    window = km.load_window(REPO / "MainWindow.ui")
    assert isinstance(window, QMainWindow)
    for name in ("clock", "nextSession", "logo", "room200title", "room208speaker"):
        assert window.findChild(QLabel, name) is not None


def test_load_window_reports_a_missing_file(qapp, tmp_path):
    missing = tmp_path / "missing.ui"
    with pytest.raises(OSError, match="can't open"):
        km.load_window(missing)


def test_load_window_reports_a_file_that_is_not_a_ui(qapp, tmp_path):
    bad = tmp_path / "bad.ui"
    bad.write_text("not xml", encoding="utf-8")
    with pytest.raises(OSError, match="can't load"):
        km.load_window(bad)


# --- the once-a-second update ----------------------------------------------


@pytest.fixture
def window(qapp):
    return km.load_window(REPO / "MainWindow.ui")


def label(window, name):
    return window.findChild(QLabel, name)


def logo(color):
    pixmap = QPixmap(2, 2)
    pixmap.fill(color)
    return pixmap


def test_tick_shows_the_next_session_and_blanks_empty_rooms(window):
    session = km.Session(
        1000 + 30 * 60, {"200": km.Talk("Git", "Ann"), "208": km.Talk("BSD", "Joe")}
    )
    monitor = km.Monitor(window, [session], [], clock=lambda: 1001.5)
    monitor.tick()
    assert label(window, "clock").text() == time.strftime(
        "%H:%M:%S", time.localtime(1001.5)
    )
    assert label(window, "nextSession").text() == "Next session in 29m"
    assert label(window, "room200title").text() == "Git"
    assert label(window, "room200speaker").text() == "Ann"
    assert label(window, "room208title").text() == "BSD"
    assert label(window, "room201title").text() == km.EMPTY_TITLE
    assert label(window, "room201speaker").text() == km.EMPTY_SPEAKER


def test_tick_moves_on_after_the_grace_period(window):
    first = km.Session(0, {"200": km.Talk("First", "A")})
    second = km.Session(3600, {"200": km.Talk("Second", "B")})
    now = [km.SESSION_GRACE_SECONDS - 1]
    monitor = km.Monitor(window, [first, second], [], clock=lambda: now[0])
    monitor.tick()
    assert label(window, "room200title").text() == "First"
    assert label(window, "nextSession").text() == "Next session in -10m"
    now[0] = km.SESSION_GRACE_SECONDS + 1
    monitor.tick()
    assert label(window, "room200title").text() == "Second"
    assert monitor.sessions == [second]


def test_tick_after_the_last_session_leaves_the_board_as_it_was(window):
    label(window, "nextSession").setText("unchanged")
    monitor = km.Monitor(window, [km.Session(0)], [], clock=lambda: 10_000)
    monitor.tick()
    assert monitor.sessions == []
    assert label(window, "nextSession").text() == "unchanged"


def test_logo_rotates_every_four_seconds(window):
    red, green, blue = logo("red"), logo("green"), logo("blue")
    now = [8]
    monitor = km.Monitor(window, [], [red, green, blue], clock=lambda: now[0])
    monitor.tick()
    assert monitor.logos == [green, blue, red]
    assert label(window, "logo").pixmap().toImage() == green.toImage()
    for now[0] in (9, 10, 11):
        monitor.tick()
    assert monitor.logos == [green, blue, red]
    now[0] = 12
    monitor.tick()
    assert monitor.logos == [blue, red, green]


def test_tick_without_logos_does_not_fail(window):
    km.Monitor(window, [], [], clock=lambda: 4).tick()


def test_monitor_needs_the_room_labels(qapp):
    empty = QMainWindow()
    with pytest.raises(LookupError, match="room200title"):
        km.Monitor(empty, [], [])


def test_start_ticks_once_a_second(window):
    monitor = km.Monitor(window, [], [])
    monitor.start()
    assert monitor.timer.isActive()
    assert monitor.timer.interval() == km.TICK_MILLISECONDS
    monitor.timer.stop()


# --- start-up ---------------------------------------------------------------


def test_main_loads_everything_and_runs_the_event_loop(qapp, monkeypatch, capsys):
    shown = []
    monkeypatch.setattr(QMainWindow, "show", lambda self: shown.append(self))
    monkeypatch.setattr(QApplication, "exec", lambda self: 7)
    assert km.main([]) == 7
    assert len(shown) == 1
    out = capsys.readouterr().out
    assert out.startswith("Session check: ")
    assert "\t200\tThe Internet's Own Boy\t(movie)" in out


def test_main_py_exits_with_mains_status(monkeypatch):
    monkeypatch.setattr(km, "main", lambda: 3)
    monkeypatch.setattr(sys, "argv", ["main.py"])
    script = str(REPO / "main.py")
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(script, run_name="__main__")
    assert stop.value.code == 3


def test_importing_main_py_does_not_start_the_display(monkeypatch):
    monkeypatch.setattr(km, "main", lambda: pytest.fail("main() ran on import"))
    namespace = runpy.run_path(str(REPO / "main.py"), run_name="main")
    assert namespace["main"] is km.main
