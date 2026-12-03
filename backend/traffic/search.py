"""Closest plates to a search, for when there is no exact match.

Plates are compared after normalising (no spaces, look-alike characters such
as O/0 and I/1 equal, any script's digits as 0-9). A plate scores high when
  - it differs from the query in few characters (one wrong character in a
    seven-character plate scores about 0.86), or
  - the query is close to a part of it (a partial or misread plate).
"""

from django.db.models import Count, Max

from anpr.text import key


def _distance(a, b):
    """Levenshtein distance: insertions, deletions and substitutions."""
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def _partial(q, s):
    """Fewest edits to turn q into some part of s (free start and end in s)."""
    prev = [0] * (len(s) + 1)
    for i, x in enumerate(q, 1):
        cur = [i]
        for j, y in enumerate(s, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return min(prev)


def score(query_key, plate_key):
    if not query_key or not plate_key:
        return 0.0
    whole = 1 - _distance(query_key, plate_key) / max(len(query_key), len(plate_key))
    part = 1 - _partial(query_key, plate_key) / len(query_key) if len(query_key) >= 3 else 0
    return max(whole, 0.9 * part)          # whole-plate likeness ranks above partial likeness


def plate_part(query):
    """The words of a search that look like a plate (contain a digit), or the whole search."""
    words = query.split()
    plate = [w for w in words if any(c.isdigit() for c in w)]
    return key("".join(plate or words))


def similar(records, query, limit=10, min_score=0.5):
    """Closest distinct plates among `records` (a filtered queryset).
    Returns [{plate_key, score, count, last_seen, latest_id}], best first."""
    q = plate_part(query)
    if len(q) < 2:
        return []
    rows = (records.exclude(plate_key="").order_by().values("plate_key")
            .annotate(count=Count("id"), last_seen=Max("time"), latest_id=Max("id")))
    found = []
    for r in rows:
        k = r["plate_key"]
        if k == q or abs(len(k) - len(q)) > max(3, len(q)):     # exact ones are the main results
            continue
        s = score(q, k)
        if s >= min_score:
            found.append({**r, "score": round(s, 3)})
    found.sort(key=lambda r: (-r["score"], -r["count"]))
    return found[:limit]
