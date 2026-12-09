"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: counters plus the busiest codecs as ``[name, count]`` pairs ranked by
descending count and then name.  It is rendered with the standard JSON
layout because it is pasted into hand-over tickets.

The summary is a pure function of the state: no clock, no randomness, so the
same batch always renders the same text.
"""

from __future__ import annotations

import json


def top_codecs(records, top=3):
    """Return the busiest codecs as ``[[name, count], ...]``."""
    counts = {}
    for record in records:
        name = record["codec"]
        counts[name] = counts.get(name, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:top]
    return [[name, count] for name, count in ranked]


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]

    accepted = int(stats.get("accepted", len(state["records"])))
    rejected = int(stats.get("rejected", 0))
    reject_reasons = dict(stats.get("reject_reasons", {}))
    cache = state.get("cache")
    cache_stats = cache.stats() if cache is not None else {
        "hits": 0, "misses": 0, "size": 0
    }

    return {
        "tracks": accepted,
        "rejected": rejected,
        "reject_reasons": reject_reasons,
        "total": accepted + rejected,
        "indexed": int(state["index"].get("indexed", 0)),
        "plans": int(stats.get("plans", 0)),
        "candidates": int(stats.get("candidates", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "top_codecs": top_codecs(state["records"]),
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1)
