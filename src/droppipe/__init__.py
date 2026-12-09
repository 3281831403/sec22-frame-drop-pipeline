"""Frame drop compensation pipeline.

Stages talk to each other through plain dicts.  The shapes below are part of the
public contract and must stay stable:

    Record = {"id": int, "track": str, "codec": str, "fps": int,
              "lost": int, "ms": int, "kbps": int}
    Hit    = {"id": str, "band": str, "score": int, "fps": int}
    Spec   = {"band": str, "min_score": int, "limit": int}
    State  = see :mod:`droppipe.pipeline`

A band is one of "b24", "b30", "b60", "b90", "b120"; the table lives in :mod:`droppipe.index`.

Work is accounted in abstract units.  Every stage charges a unit for each item it
touches (a raw line, a filed record, a posting entry, an emitted hit).  When a
caller supplies a meter the stage charges that one, otherwise it charges a
throw-away meter; that keeps the accounting free of module level state and
reproducible from run to run.
"""

__all__ = ["Meter", "__version__"]

__version__ = "1"


class Meter:
    """Accumulates abstract work units."""

    __slots__ = ("ops",)

    def __init__(self):
        self.ops = 0

    def charge(self, units=1):
        units = int(units)
        if units > 0:
            self.ops += units

    def reset(self):
        self.ops = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Meter(ops=%d)" % self.ops
