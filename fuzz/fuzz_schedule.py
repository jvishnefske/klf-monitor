"""Coverage-guided fuzzing of the schedule reader.

python fuzz/fuzz_schedule.py -max_total_time=60 fuzz/corpus/schedule
Any input is either read into sessions that hold their invariants or refused
with ScheduleError; nothing else may escape.
"""

import sys
from pathlib import Path

import atheris

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with atheris.instrument_imports():
    import klf_schedule as ks


def one_input(data: bytes) -> None:
    text = data.decode("utf-8", "replace")
    try:
        sessions = ks.parse_schedule(text.splitlines(keepends=True))
    except ks.ScheduleError:
        return
    starts = [session.start for session in sessions]
    if starts != sorted(set(starts)):
        raise AssertionError("sessions are not in strictly increasing start order")
    for session in sessions:
        if not 0 <= session.start <= ks.LATEST_START:
            raise AssertionError("start time out of range")
        if not session.rooms:
            raise AssertionError("a session without rooms")
        session.describe()
        remaining = [session]
        ks.drop_finished(remaining, session.start + ks.SESSION_GRACE_SECONDS)
        if remaining != [session]:
            raise AssertionError("a session was dropped inside its grace period")


if __name__ == "__main__":
    atheris.Setup(sys.argv, one_input)
    atheris.Fuzz()
