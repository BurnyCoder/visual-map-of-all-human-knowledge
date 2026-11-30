"""Summarize the measured wall time of successfully transferred article partitions."""
import json
import math
from statistics import median


PHASES = (
    ('Copy source inputs', 'input_seconds'), ('Join article revisions', 'join_seconds'),
    ('Independent XML census', 'census_seconds'), ('Transfer and verify', 'transfer_seconds'),
    ('Complete join', 'elapsed_seconds'),
)


def completed_joins(path):
    """Partial, redundant and interrupted attempts have no comparable end-to-end duration."""
    if not path.is_file():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding='utf8').splitlines() if line.strip()]
    return [row for row in rows if row.get('event') == 'finished' and row.get('outcome') == 'adopted']


def timing_ranges(runs):
    """Keep the denominator per measurement. A phase absent in an older receipt has no timing."""
    summary = []
    for label, key in PHASES:
        minutes = [row[key] / 60 for row in runs if key in row]
        if any(value < 0 or not math.isfinite(value) for value in minutes):
            raise ValueError(f'Invalid wall time in {key}')
        if minutes:
            # https://docs.python.org/3/library/statistics.html#statistics.median
            summary.append((label, (len(minutes), min(minutes), median(minutes), max(minutes))))
    return summary
