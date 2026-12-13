"""Bounded host pressure observations and conservative pre-operation assessment.

No privileges, background processes, or changes to machine state are required.
"""
import datetime
import os
import shutil
import time
from pathlib import Path

GIB = 1024 ** 3
POLICY = {
    'minimum_window_seconds': 60,
    'minimum_available_bytes': 2 * GIB,
    'warning_available_bytes': 3 * GIB,
    'memory_full_unsafe_pct': 5.0,
    'memory_full_warning_pct': 1.0,
    'io_full_unsafe_pct': 20.0,
    'io_full_warning_pct': 10.0,
    'swap_in_unsafe_bytes_per_second': 1024 ** 2,
    'swap_out_unsafe_bytes_per_second': 1024 ** 2,
    'disk_minimum_free_bytes': 2 * GIB,
}


def _pairs(path):
    values = {}
    for line in Path(path).read_text().splitlines():
        parts = line.replace(':', '').split()
        if len(parts) >= 2:
            values[parts[0]] = int(parts[1])
    return values


def _psi(kind):
    lines = Path('/proc/pressure', kind).read_text().splitlines()
    return {parts[0]: {k: float(v) for k, v in (item.split('=') for item in parts[1:])}
            for parts in (line.split() for line in lines)}


def sample(path='/'):
    mem = _pairs('/proc/meminfo')
    vm = _pairs('/proc/vmstat')
    disk = shutil.disk_usage(path)
    return {'timestamp': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'monotonic': time.monotonic(),
            'memory_available_bytes': mem['MemAvailable'] * 1024,
            'memory_total_bytes': mem['MemTotal'] * 1024,
            'swap_total_bytes': mem['SwapTotal'] * 1024,
            'swap_used_bytes': (mem['SwapTotal'] - mem['SwapFree']) * 1024,
            'swap_in_pages': vm['pswpin'], 'swap_out_pages': vm['pswpout'],
            'oom_kills_since_boot': vm['oom_kill'],
            'page_size': os.sysconf('SC_PAGE_SIZE'),
            'pressure': {kind: _psi(kind) for kind in ('cpu', 'memory', 'io')},
            'disk_free_bytes': disk.free, 'disk_total_bytes': disk.total}


def assess(samples, policy=None):
    p = {**POLICY, **(policy or {})}
    if len(samples) < 2:
        return {'state': 'UNKNOWN', 'reasons': ['At least two samples are required.']}
    duration = samples[-1]['monotonic'] - samples[0]['monotonic']
    if duration < p['minimum_window_seconds']:
        return {'state': 'UNKNOWN', 'reasons': ['Observation window is too short.'], 'duration_seconds': duration}
    rates = []
    for a, b in zip(samples, samples[1:]):
        dt = b['monotonic'] - a['monotonic']
        if dt <= 0 or b['swap_in_pages'] < a['swap_in_pages'] or b['swap_out_pages'] < a['swap_out_pages'] or b['oom_kills_since_boot'] < a['oom_kills_since_boot']:
            return {'state': 'UNKNOWN', 'reasons': ['Invalid sampling interval or counter reset.']}
        rates.append({'swap_in_bytes_per_second': (b['swap_in_pages'] - a['swap_in_pages']) * b['page_size'] / dt,
                      'swap_out_bytes_per_second': (b['swap_out_pages'] - a['swap_out_pages']) * b['page_size'] / dt})
    unsafe, warnings = [], []
    if samples[-1]['oom_kills_since_boot'] > samples[0]['oom_kills_since_boot']:
        unsafe.append('OOM kill observed during the observation window')
    for s, rate in zip(samples, [rates[0], *rates]):
        memfull = s['pressure']['memory']['full']['avg10']
        iofull = s['pressure']['io']['full']['avg10']
        if s['memory_available_bytes'] < p['minimum_available_bytes']: unsafe.append('Available memory below minimum')
        elif s['memory_available_bytes'] < p['warning_available_bytes']: warnings.append('Available memory below warning threshold')
        if memfull >= p['memory_full_unsafe_pct']: unsafe.append('Memory full pressure above limit')
        elif memfull >= p['memory_full_warning_pct']: warnings.append('Memory full pressure elevated')
        if iofull >= p['io_full_unsafe_pct'] and (rate['swap_in_bytes_per_second'] > p['swap_in_unsafe_bytes_per_second'] or rate['swap_out_bytes_per_second'] > p['swap_out_unsafe_bytes_per_second']):
            unsafe.append('High I/O full pressure with active swapping')
        elif iofull >= p['io_full_warning_pct']: warnings.append('I/O full pressure elevated')
        if s['disk_free_bytes'] < p['disk_minimum_free_bytes']: unsafe.append('Insufficient free disk space')
    reasons = sorted(set(unsafe or warnings))
    return {'state': 'UNSAFE' if unsafe else 'WARNING' if warnings else 'SAFE',
            'reasons': reasons, 'duration_seconds': duration, 'interval_rates': rates,
            'policy': p, 'latest': samples[-1],
            'limitation': 'Host-only sampled thresholds cannot predict future workload spikes; OOM events before the observation and project processes require separate inspection.'}


def observe(duration=60, interval=5, path='/'):
    if duration < POLICY['minimum_window_seconds'] or interval <= 0 or interval > duration:
        raise ValueError('A window of at least 60 seconds and a positive interval no longer than the window are required.')
    start = time.monotonic()
    samples = [sample(path)]
    while time.monotonic() - start < duration:
        time.sleep(min(interval, duration - (time.monotonic() - start)))
        samples.append(sample(path))
    return samples, assess(samples)
