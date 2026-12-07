"""Aggregate the complete filtered result, independently of table pagination."""
from collections import Counter
from datetime import date, timedelta
from math import ceil

KINDS = ('placed', 'received', 'missed')


def summarize_calls(records, date_range=None):
    counts = Counter(kind for kind, _ in records)
    dated = []
    undated = 0
    for kind, record in records:
        try:
            day = date.fromisoformat(record.get('date', '')[:10])
        except (ValueError, TypeError):
            undated += 1
            continue
        dated.append((day, kind))
    bounds = [day for day, _ in dated]
    if date_range:
        bounds.extend(date.fromisoformat(v) for v in date_range)
    result = dict(total=len(records), counts={k:counts[k] for k in KINDS}, undated=undated, bins=[], step=1)
    if not bounds:
        return result
    start, end = min(bounds), max(bounds)
    step = max(1, ceil(((end - start).days + 1) / 40))
    buckets = {}
    for day, kind in dated:
        index = (day - start).days // step
        buckets.setdefault(index, Counter())[kind] += 1
    for index in range(((end - start).days // step) + 1):
        first = start + timedelta(days=index * step)
        last = first + timedelta(days=min((end-first).days, step-1))
        values = buckets.get(index, Counter())
        result['bins'].append(dict(start=first.isoformat(), end=last.isoformat(),
                                   total=sum(values.values()), counts={k:values[k] for k in KINDS}))
    result.update(step=step, start=start.isoformat(), end=end.isoformat())
    return result
