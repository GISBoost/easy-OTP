"""Warn when an analysis date is outside the GTFS calendar.

OTP 1.5 rejects a request that includes transit when the date is outside
the feed (TransitTimesException). It does not fall back to walking.
Callers keep running and return an empty result; this module only warns.
"""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path


OUTSIDE_CALENDAR = (
    "{0}: {1} is outside the GTFS calendar ({2}). "
    "TRANSIT mode does not fall back to walking, so OTP rejects the request "
    "and the output stays empty."
)
GAP_IN_CALENDAR = (
    "{0}: {1} falls in a gap in the GTFS calendar (windows span {2}, "
    "but no service covers this date). "
    "TRANSIT mode does not fall back to walking, so OTP rejects the request "
    "and the output stays empty."
)
NO_SERVICE_DATES = (
    "{0}: no services cover {1}. "
    "TRANSIT mode does not fall back to walking, so OTP rejects the request "
    "and the output stays empty."
)
WEEKEND = (
    "ANALYSIS_DATE is a {0} ({1}). Weekend transit schedules may differ "
    "significantly from weekday analyses."
)
NO_CALENDAR = "No calendar.txt in {0} - cannot validate analysis date."
ACTIVE = "{0}: {1} service(s) active on {2}."
READ_ERROR = "Could not read {0} for date validation: {1}"


def _iso(yyyymmdd: int) -> str:
    text = f"{yyyymmdd:08d}"
    return f"{text[0:4]}-{text[4:6]}-{text[6:8]}"


def _window(starts: list[int], ends: list[int]) -> str:
    return f"{_iso(min(starts))} – {_iso(max(ends))}"


def warn_gtfs_date(gtfs_files, analysis_date, feedback, tr) -> bool:
    """Warn if ``analysis_date`` is outside every ``calendar.txt`` window.

    Does not raise. Returns True when at least one feed was read and no
    service window covers the date. ``analysis_date`` needs
    ``toString('yyyyMMdd')`` and ``dayOfWeek()`` (Qt: 1 = Monday … 7 = Sunday).
    ``tr`` is the algorithm's ``self.tr`` so the lookup uses that class context.
    Weekday flags and ``calendar_dates.txt`` are not consulted: a date inside
    a service's start/end still counts as covered.
    """
    date_str = analysis_date.toString("yyyyMMdd")
    date_int = int(date_str)
    date_iso = _iso(date_int)
    outside = False

    day_of_week = analysis_date.dayOfWeek()
    if day_of_week >= 6:
        day_name = "Saturday" if day_of_week == 6 else "Sunday"
        feedback.pushWarning(tr(WEEKEND).format(day_name, date_iso))

    for gtfs_path in gtfs_files:
        name = Path(str(gtfs_path)).name
        try:
            with zipfile.ZipFile(str(gtfs_path)) as zipped:
                cal_name = next(
                    (
                        entry
                        for entry in zipped.namelist()
                        if entry.split("/")[-1] == "calendar.txt"
                    ),
                    None,
                )
                if cal_name is None:
                    feedback.pushWarning(tr(NO_CALENDAR).format(name))
                    continue
                with zipped.open(cal_name) as raw:
                    reader = csv.DictReader(
                        io.TextIOWrapper(raw, encoding="utf-8-sig")
                    )
                    active = 0
                    starts: list[int] = []
                    ends: list[int] = []
                    for row in reader:
                        try:
                            start = int(row["start_date"])
                            end = int(row["end_date"])
                        except (KeyError, ValueError, TypeError):
                            continue
                        starts.append(start)
                        ends.append(end)
                        if start <= date_int <= end:
                            active += 1
        except Exception as exc:  # noqa: BLE001 — bad zip must not abort the run
            feedback.pushWarning(tr(READ_ERROR).format(name, exc))
            continue

        if active == 0:
            outside = True
            if not starts:
                feedback.pushWarning(tr(NO_SERVICE_DATES).format(name, date_iso))
            elif date_int < min(starts) or date_int > max(ends):
                feedback.pushWarning(
                    tr(OUTSIDE_CALENDAR).format(name, date_iso, _window(starts, ends))
                )
            else:
                feedback.pushWarning(
                    tr(GAP_IN_CALENDAR).format(name, date_iso, _window(starts, ends))
                )
        else:
            feedback.pushInfo(tr(ACTIVE).format(name, active, date_iso))

    return outside
