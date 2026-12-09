"""Request validation and result assembly.

Validation is kept shallow on purpose: the caller is the entry point, the level
table already types the target, and a deep check would duplicate the work.

Assembly walks the record table, orders the result best first and trims it to
the limit before the score floor is applied, so a floor never has to look at
more entries than the caller asked for.

One unit is charged per record examined.
"""

from __future__ import annotations

from . import Meter
from . import index as index_mod

SCORE_MAX = 1000
LIMIT_MAX = 50

_FIELDS = ("band", "min_score", "limit")


def validate(spec):
    """Return ``(ok, reason)`` for a request."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if "band" not in spec or "min_score" not in spec or "limit" not in spec:
        return False, "bad_keys"
    if spec["band"] not in index_mod.LEVEL_BY_NAME:
        return False, "bad_band"
    return True, ""


def _hit(record, name, score):
    return {
        "id": record["track"],
        "band": name,
        "score": round(float(score), 3),
        "fps": record["fps"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for a request."""
    meter = meter if meter is not None else Meter()
    name = spec["band"]
    limit = spec["limit"]
    floor = spec["min_score"]
    level = index_mod.LEVEL_BY_NAME[name]

    hits = cache.get(spec)
    if hits is None:
        hits = []
        for record in index["records"]:
            meter.charge(1)
            hits.append(_hit(record, name, index_mod.score_of(record, level)))
        cache.put(spec, hits)
    hits.sort(key=lambda hit: -hit["score"])
    del hits[limit:]
    return [hit for hit in hits if hit["score"] >= floor]
