"""Request validation and result assembly.

A request is a plain dict with exactly the three contract keys::

    Spec = {"band": str, "min_score": int, "limit": int}

The band must be one of the five level names; ``min_score`` is an integer in
``[0, SCORE_MAX]`` (booleans are not integers here) and ``limit`` is an
integer in ``[1, LIMIT_MAX]``.  Anything else is rejected with a reason code
before any state, cache or meter is touched.

Assembly reads the band's pre-sorted compensation table from the index and
looks at only the first ``limit`` entries -- the short list the caller asked
for -- then applies the score floor.  Because the table is already ordered by
descending score, filtering the top-``limit`` prefix by the floor yields the
same rows as filtering first and trimming afterwards.  Hit dictionaries are
returned as fresh copies so a caller can never mutate the cached table.

One unit is charged per compensation entry examined on a cache miss; cache
hits do no metered table work.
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
    if set(spec.keys()) != set(_FIELDS):
        return False, "bad_keys"

    band = spec["band"]
    if not isinstance(band, str) or band not in index_mod.LEVEL_BY_NAME:
        return False, "bad_band"

    floor = spec["min_score"]
    # ``type(x) is int`` deliberately excludes bool (a bool is an int subclass).
    if type(floor) is not int or not (0 <= floor <= SCORE_MAX):
        return False, "bad_score"

    limit = spec["limit"]
    if type(limit) is not int or not (1 <= limit <= LIMIT_MAX):
        return False, "bad_limit"

    return True, ""


def _copy_hit(hit):
    return {"id": hit["id"], "band": hit["band"], "score": hit["score"],
            "fps": hit["fps"]}


def run(index, cache, spec, meter=None):
    """Assemble the hits for a valid request.

    The cache key is ``(band, limit)``; the stored value is the band's
    best-first top-``limit`` compensation prefix, independent of the score
    floor, so requests that share a band and limit but differ in floor share
    one entry and still get the correct floor narrowing.
    """
    meter = meter if meter is not None else Meter()
    name = spec["band"]
    limit = spec["limit"]
    floor = spec["min_score"]

    short = cache.get(spec)
    if short is None:
        table = index["tables"][name]
        short = table[:limit]
        meter.charge(len(short))
        cache.put(spec, short)

    return [_copy_hit(hit) for hit in short if hit["score"] >= floor]
