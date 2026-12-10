"""End to end wiring.

``build`` turns a batch of raw lines into the state every later call works
against; ``plan`` answers one request (rejecting malformed requests without
mutating the run); ``summarize`` and ``text`` expose the run summary.

The intake parses the whole iterable in one pass; the record list is the
registry and the index holds the compact per-band compensation tables.  The
meter supplied by a caller accounts for build/intake work; the state keeps
its own meter for request work so a measurement can read the two costs
separately.
"""

from __future__ import annotations

from . import Meter
from . import cache as cache_mod
from . import index as index_mod
from . import ingest as ingest_mod
from . import query as query_mod
from . import report as report_mod

DEFAULT_CAPACITY = 8


def build(lines, capacity=DEFAULT_CAPACITY, meter=None):
    """Build the state for a batch of raw lines."""
    meter = meter if meter is not None else Meter()
    records, reasons = ingest_mod.parse_lines(lines, meter=meter)
    index_obj = index_mod.build(records, meter=meter)
    rejected = sum(reasons.values())
    return {
        "capacity": capacity,
        "records": records,
        "index": index_obj,
        "cache": cache_mod.Cache(capacity),
        "meter": Meter(),
        "stats": {
            "accepted": len(records),
            "rejected": rejected,
            "reject_reasons": reasons,
            "plans": 0,
            "candidates": 0,
        },
    }


def plan(state, spec):
    """Answer one request; ``{"ok": bool, "hits": [...]}``.

    Malformed requests return ``ok: False`` with a reason and leave the
    counters, cache, meter and index untouched.
    """
    ok, reason = query_mod.validate(spec)
    if not ok:
        return {"ok": False, "hits": [], "reason": reason}
    hits = query_mod.run(
        state["index"], state["cache"], spec, meter=state["meter"]
    )
    state["stats"]["plans"] += 1
    state["stats"]["candidates"] += len(hits)
    return {"ok": True, "hits": hits}


def summarize(state):
    """Return the run summary for a state."""
    return report_mod.build(state)


def text(state):
    """Return the rendered run summary for a state."""
    return report_mod.render(report_mod.build(state))
