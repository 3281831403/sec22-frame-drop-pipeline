"""Intake for raw frame track lines.

A raw line is six ``|``-separated segments::

    name|codec|fps|lost|ms|kbps

Intake is the gate of the whole pipeline: every rule in the field contract is
enforced here so that malformed tracks never reach the registry.  Rejected
lines are counted by reason code and do not touch any existing statistics.

Validation mirrors the independent reference reader used by the measurement
script: the track name must match ``[a-z][a-z0-9_-]{1,15}``, the codec must
be one of the known spellings (compared case-insensitively after trimming),
and every numeric field must be an integer inside its documented range.

Each line touched costs one unit; each accepted record is normalised once and
carries its acceptance-order id starting at zero.
"""

from __future__ import annotations

import re

from . import Meter

KINDS = ("h264", "hevc", "av1", "vp9")
KIND_SET = frozenset(KINDS)

# (field, low, high) bounds from the track field contract.
FIELDS = (
    ("fps", 1, 240),
    ("lost", 0, 200000),
    ("ms", 200, 7200000),
    ("kbps", 50, 60000),
)

NAME_PATTERN = re.compile(r"[a-z][a-z0-9_-]{1,15}\Z")
NUMBER_PATTERN = re.compile(r"-?[0-9]{1,7}\Z")

REASON_BAD_FIELDS = "bad_fields"
REASON_BAD_NAME = "bad_name"
REASON_BAD_CODEC = "bad_codec"
REASON_BAD_NUMBER = "bad_number"
REASON_BAD_RANGE = "bad_range"


def clean_kind(kind):
    """Normalise a codec spelling for storage and display."""
    return kind.strip().lower()


def _bump(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def check_line(line):
    """Return ``(record_without_id, "")`` or ``(None, reason_code)``.

    The returned record uses the canonical field order and a lower-cased
    codec; the caller assigns the acceptance-order ``id``.
    """
    parts = line.strip().split("|")
    if len(parts) != 6:
        return None, REASON_BAD_FIELDS
    name, kind_text, t_fps, t_lost, t_ms, t_kbps = parts

    if not NAME_PATTERN.match(name):
        return None, REASON_BAD_NAME

    codec = clean_kind(kind_text)
    if codec not in KIND_SET:
        return None, REASON_BAD_CODEC

    values = {}
    for text, (field, low, high) in zip(
        (t_fps, t_lost, t_ms, t_kbps), FIELDS
    ):
        if not NUMBER_PATTERN.match(text):
            return None, REASON_BAD_NUMBER
        value = int(text)
        if not low <= value <= high:
            return None, REASON_BAD_RANGE
        values[field] = value

    return (
        {
            "track": name,
            "codec": codec,
            "fps": values["fps"],
            "lost": values["lost"],
            "ms": values["ms"],
            "kbps": values["kbps"],
        },
        "",
    )


def parse_lines(lines, meter=None):
    """Split and validate raw lines into canonical records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the
    number of lines dropped for it; ids are assigned in acceptance order
    starting at 0.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}
    for line in lines:
        meter.charge(1)  # one raw line touched
        payload, code = check_line(line)
        if payload is None:
            _bump(reasons, code)
            continue
        record = {"id": len(records)}
        record.update(payload)
        records.append(record)
    return records, reasons
