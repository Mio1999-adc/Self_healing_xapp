"""Conservative counter rates that preserve missingness and runtime identity."""
import math


def counter_rate(previous, current, previous_time, current_time, previous_identity, current_identity):
    """Return a rate and interval or an explicit reason a rate is unavailable.

    Times must be monotonic seconds from the same host clock. A runtime change
    establishes a new baseline; the old counter must never be carried forward.
    """
    values = (previous, current, previous_time, current_time)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
        return {'rate': None, 'interval_seconds': None, 'reason': 'missing_or_invalid'}
    if previous_identity is None or current_identity is None:
        return {'rate': None, 'interval_seconds': None, 'reason': 'missing_identity'}
    if previous_identity != current_identity:
        return {'rate': None, 'interval_seconds': None, 'reason': 'runtime_changed'}
    dt = current_time - previous_time
    if dt <= 0:
        return {'rate': None, 'interval_seconds': None, 'reason': 'invalid_interval'}
    if previous < 0 or current < 0:
        return {'rate': None, 'interval_seconds': dt, 'reason': 'invalid_counter'}
    if current < previous:
        return {'rate': None, 'interval_seconds': dt, 'reason': 'counter_reset'}
    return {'rate': (current - previous) / dt, 'interval_seconds': dt, 'reason': None}


def cpu_percent(total_before, total_after, system_before, system_after, online_cpus, identity_before, identity_after):
    """Docker CPU percentage; unavailable if counters are reset or incomplete."""
    args = (total_before, total_after, system_before, system_after, online_cpus)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 for v in args):
        return None
    if identity_before is None or identity_before != identity_after or online_cpus <= 0:
        return None
    cpu_delta, system_delta = total_after - total_before, system_after - system_before
    if cpu_delta < 0 or system_delta <= 0:
        return None
    return 100.0 * cpu_delta * online_cpus / system_delta
