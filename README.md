# klf-monitor

A public display for Kansas Linux Fest: a clock, the talk in each room for the next
session, and a rotating sponsor logo.

## Run

    python3 -m pip install -r requirements.txt   # PySide6 (Qt 6)
    python3 main.py

`run.sh` starts it on the Raspberry Pi. The window layout is `MainWindow.ui`, loaded at
run time, so it can be edited in Qt Designer without a code generation step. The talks
are in `schedule.tab`, one per line, tab-separated: Unix start time, room, title,
speaker. Lines that start with `#` are comments.

## Test

    python3 -m pip install --require-hashes -r .github/requirements-test.txt
    QT_QPA_PLATFORM=offscreen python3 -m pytest --cov

`fuzz/fuzz_schedule.py` fuzzes the schedule reader with atheris; CI runs it for 60 s on
pull requests and 600 s nightly.
