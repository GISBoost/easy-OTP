"""Calendar-window warnings. No QGIS and no OTP."""

from __future__ import annotations

import zipfile
from pathlib import Path

from easy_otp.core.gtfs_calendar import (
    GAP_IN_CALENDAR,
    NO_CALENDAR,
    NO_SERVICE_DATES,
    OUTSIDE_CALENDAR,
    warn_gtfs_date,
)

_HEADER = (
    "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,"
    "start_date,end_date\n"
)


class _Date:
    def __init__(self, yyyymmdd: str, day_of_week: int) -> None:
        self._yyyymmdd = yyyymmdd
        self._day_of_week = day_of_week

    def toString(self, fmt: str) -> str:
        assert fmt == "yyyyMMdd"
        return self._yyyymmdd

    def dayOfWeek(self) -> int:
        return self._day_of_week


class _Feedback:
    def __init__(self) -> None:
        self.warnings: list[str] = []
        self.infos: list[str] = []

    def pushWarning(self, message: str) -> None:
        self.warnings.append(message)

    def pushInfo(self, message: str) -> None:
        self.infos.append(message)


def _feed(path: Path, body: str, name: str = "calendar.txt") -> None:
    with zipfile.ZipFile(path, "w") as zipped:
        zipped.writestr(name, body)


def test_date_before_window_names_the_calendar_and_does_not_raise(tmp_path: Path):
    """Poznań 2026-09-16: the published window starts the next day."""
    feed = tmp_path / "poznan.zip"
    _feed(
        feed,
        _HEADER
        + "4,0,0,0,0,0,0,1,20260917,20260930\n"
        + "1,0,1,1,1,0,0,0,20260917,20260930\n",
    )
    feedback = _Feedback()

    outside = warn_gtfs_date(
        [feed], _Date("20260916", 3), feedback, tr=lambda text: text
    )

    assert outside is True
    assert feedback.infos == []
    assert len(feedback.warnings) == 1
    assert feedback.warnings[0] == OUTSIDE_CALENDAR.format(
        "poznan.zip", "2026-09-16", "2026-09-17 – 2026-09-30"
    )
    assert "does not fall back to walking" in feedback.warnings[0]
    assert "output stays empty" in feedback.warnings[0]


def test_date_inside_window_is_not_a_warning(tmp_path: Path):
    feed = tmp_path / "poznan.zip"
    _feed(feed, _HEADER + "1,0,1,1,1,0,0,0,20260916,20260930\n")
    feedback = _Feedback()

    outside = warn_gtfs_date(
        [feed], _Date("20260916", 3), feedback, tr=lambda text: text
    )

    assert outside is False
    assert feedback.warnings == []
    assert feedback.infos == ["poznan.zip: 1 service(s) active on 2026-09-16."]


def test_gap_between_windows_is_not_described_as_outside_the_span(tmp_path: Path):
    feed = tmp_path / "gap.zip"
    _feed(
        feed,
        _HEADER
        + "a,1,1,1,1,1,0,0,20260901,20260910\n"
        + "b,1,1,1,1,1,0,0,20260920,20260930\n",
    )
    feedback = _Feedback()

    outside = warn_gtfs_date(
        [feed], _Date("20260915", 2), feedback, tr=lambda text: text
    )

    assert outside is True
    assert feedback.warnings == [
        GAP_IN_CALENDAR.format(
            "gap.zip", "2026-09-15", "2026-09-01 – 2026-09-30"
        )
    ]


def test_empty_calendar_and_missing_calendar_stay_warnings(tmp_path: Path):
    empty = tmp_path / "empty.zip"
    _feed(empty, _HEADER)
    missing = tmp_path / "missing.zip"
    _feed(missing, "stop_id,stop_name\n1,A\n", name="stops.txt")
    feedback = _Feedback()

    outside = warn_gtfs_date(
        [empty, missing], _Date("20260916", 3), feedback, tr=lambda text: text
    )

    assert outside is True
    assert feedback.warnings == [
        NO_SERVICE_DATES.format("empty.zip", "2026-09-16"),
        NO_CALENDAR.format("missing.zip"),
    ]


def test_unreadable_zip_warns_and_does_not_raise(tmp_path: Path):
    broken = tmp_path / "broken.zip"
    broken.write_bytes(b"not a zip")
    feedback = _Feedback()

    outside = warn_gtfs_date(
        [broken], _Date("20260916", 3), feedback, tr=lambda text: text
    )

    assert outside is False
    assert len(feedback.warnings) == 1
    assert feedback.warnings[0].startswith(
        "Could not read broken.zip for date validation:"
    )


def test_weekend_inside_the_window_keeps_the_weekend_warning(tmp_path: Path):
    feed = tmp_path / "week.zip"
    _feed(feed, _HEADER + "1,1,1,1,1,1,1,1,20260901,20260930\n")
    feedback = _Feedback()

    outside = warn_gtfs_date(
        [feed], _Date("20260919", 6), feedback, tr=lambda text: text
    )

    assert outside is False
    assert feedback.warnings == [
        "ANALYSIS_DATE is a Saturday (2026-09-19). Weekend transit schedules "
        "may differ significantly from weekday analyses."
    ]
    assert feedback.infos == ["week.zip: 1 service(s) active on 2026-09-19."]
