"""Bounded store for assembled request results.

The key of an entry is the band and the limit: the two things that decide how
long a result list may be.  The store keeps at most ``capacity`` residents;
when a new distinct key arrives at capacity the oldest resident (FIFO, using
dict insertion order) is evicted, so behaviour is reproducible run to run.
A capacity of zero is a real zero-resident quota: nothing is retained.

Values are handed back exactly as they were stored; callers must not mutate
them (the query layer returns fresh copies of the hits).
"""

from __future__ import annotations


class Cache:
    """A small key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = {}
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key_of(spec):
        return (spec.get("band"), spec.get("limit"))

    def get(self, spec):
        key = self.key_of(spec)
        if key in self._data:
            self.hits += 1
            return self._data[key]
        self.misses += 1
        return None

    def put(self, spec, value):
        key = self.key_of(spec)
        if key in self._data:
            self._data[key] = value
            return
        if self.capacity <= 0:
            return
        while len(self._data) >= self.capacity:
            oldest = next(iter(self._data))
            del self._data[oldest]
        self._data[key] = value

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return sorted(self._data, key=repr)
