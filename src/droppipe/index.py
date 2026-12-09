"""Stability estimates and rate-band compensation tables.

Every accepted record can serve the bands whose target frame rate does not
exceed the track's own frame rate.  At build time the registry files each
record under every band it feeds and pre-sorts that band's compensation
table best-first (stable tie break on the track name, matching the reference
oracle).  A request then walks only the short prefix its limit asks for
instead of the whole table.

The stability score is the percentage of the band budget that reaches the
output after the drop burden is accounted for::

    lost_per_minute = lost * 60000 // max(1, ms)
    score = clamp(1000 - lost_per_minute, 0, 1000)

The score is independent of the band: the band decides *whether* a record
feeds it (``fps >= level.fps``), the score decides its rank.

Serialisation writes the compact compensation projection -- one
``[track, fps, score]`` row per accepted record -- as canonical compact JSON
without a clock, so two builds of the same batch produce byte-identical
payloads and a payload round-trips byte for byte.

One unit is charged per record registered.  The per-band placement and table
construction are the compact index work and are not billed per entry; the
metered query path charges only the compensation entries it actually reads.
"""

from __future__ import annotations

import json

from . import Meter

LEVELS = (
    {"name": "b24", "fps": 24},
    {"name": "b30", "fps": 30},
    {"name": "b60", "fps": 60},
    {"name": "b90", "fps": 90},
    {"name": "b120", "fps": 120},
)

LEVEL_BY_NAME = {level["name"]: level for level in LEVELS}
LEVEL_NAMES = tuple(level["name"] for level in LEVELS)

SCORE_MAX = 1000
SCORE_MIN = 0

_MAGIC = "FDP1"
_FORMAT_VERSION = 1


def score_of(record, level=None):
    """Predicted stability score (an int in ``[0, 1000]``).

    ``level`` is accepted for API compatibility; the drop-burden estimate is
    band independent.
    """
    lost = int(record["lost"])
    duration_ms = max(1, int(record["ms"]))
    lost_per_minute = lost * 60000 // duration_ms
    score = SCORE_MAX - lost_per_minute
    if score < SCORE_MIN:
        return SCORE_MIN
    if score > SCORE_MAX:
        return SCORE_MAX
    return int(score)


def feeds(record, level):
    """True when this record can serve the band at all."""
    return int(record["fps"]) >= int(level["fps"])


def _hit(record, name, score):
    return {
        "id": record["track"],
        "band": name,
        "score": score,
        "fps": int(record["fps"]),
    }


def _empty_index(rows=None):
    postings = {name: [] for name in LEVEL_NAMES}
    tables = {name: [] for name in LEVEL_NAMES}
    return {
        "records": [],
        "levels": [dict(level) for level in LEVELS],
        "postings": postings,
        "tables": tables,
        "rows": list(rows or []),
        "indexed": 0,
    }


def build(records, meter=None):
    """File every record under the bands it feeds and build sorted tables."""
    meter = meter if meter is not None else Meter()
    index = _empty_index()
    postings = index["postings"]
    tables = index["tables"]
    rows = index["rows"]

    for record in records:
        meter.charge(1)  # one registration action per accepted track
        score = score_of(record)
        rows.append([record["track"], int(record["fps"]), score])
        for level in LEVELS:
            name = level["name"]
            if feeds(record, level):
                postings[name].append(record["id"])
                tables[name].append(_hit(record, name, score))

    for name in LEVEL_NAMES:
        # Best first; equal scores break on the track name, exactly like the
        # independent reference ordering.  Sort is stable for exact ties.
        tables[name].sort(key=lambda hit: (-hit["score"], hit["id"]))

    index["records"] = list(records)
    index["indexed"] = sum(len(ids) for ids in postings.values())
    return index


def serialize(index):
    """Write the compact compensation structure out as canonical bytes."""
    payload = {
        "m": _MAGIC,
        "v": _FORMAT_VERSION,
        "r": index["rows"],
    }
    return json.dumps(
        payload, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output.

    The compact rows carry track, frame rate and the precomputed score; the
    per-band postings and sorted compensation tables are reconstructed from
    the fixed level table, so a restored index answers requests exactly like
    a freshly built one and re-serialises to the same bytes.
    """
    payload = json.loads(data.decode("utf-8"))
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown index payload")
    rows = [[row[0], int(row[1]), int(row[2])] for row in payload["r"]]

    index = _empty_index(rows)
    postings = index["postings"]
    tables = index["tables"]
    for record_id, (track, fps, score) in enumerate(rows):
        for level in LEVELS:
            name = level["name"]
            if fps >= level["fps"]:
                postings[name].append(record_id)
                tables[name].append(
                    {"id": track, "band": name, "score": score, "fps": fps}
                )
    for name in LEVEL_NAMES:
        tables[name].sort(key=lambda hit: (-hit["score"], hit["id"]))
    index["indexed"] = sum(len(ids) for ids in postings.values())
    return index
