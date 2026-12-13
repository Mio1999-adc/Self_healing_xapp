"""Portable sequential RCAEval acquisition, independent of RIC infrastructure."""
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from data_pipeline.dataset_downloader import REVISION, acquire, case_files
from research_portable.resource_safety import observe, sample

INDEX_SHA256 = 'ec0008c90d0c97076bc98370ac824c3c5a49be95d00bd6d6044ea8061861d271'
INDEX_SIZE = 31157


def safety_check(destination, minimum_memory=3 * 1024**3, minimum_disk=5 * 1024**3):
    destination = Path(destination); destination.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(destination).free < minimum_disk:
        raise RuntimeError('Insufficient disk space for bounded acquisition')
    try:
        lines = Path('/proc/meminfo').read_text().splitlines()
        available = next(int(x.split()[1]) * 1024 for x in lines if x.startswith('MemAvailable:'))
        pressure = Path('/proc/pressure/memory').read_text()
        full = next(float(part.split('=')[1]) for line in pressure.splitlines() if line.startswith('full ') for part in line.split() if part.startswith('avg10='))
        io = Path('/proc/pressure/io').read_text()
        io_full = next(float(part.split('=')[1]) for line in io.splitlines() if line.startswith('full ') for part in line.split() if part.startswith('avg10='))
    except (OSError, StopIteration, ValueError) as exc:
        raise RuntimeError('Resource safety information unavailable; acquisition not started') from exc
    if available < minimum_memory or full >= 1 or io_full >= 10:
        raise RuntimeError(f'Resource guard: available={available}, memory_full={full}, io_full={io_full}')
    return {'memory_available_bytes': available, 'memory_full_avg10': full, 'io_full_avg10': io_full}


def verified_cases(root):
    import pyarrow.parquet as pq
    root = Path(root)
    index = root / 'cases.parquet'
    if not index.is_file() or hashlib.sha256(index.read_bytes()).hexdigest() != INDEX_SHA256:
        raise ValueError('Case index is missing or fails pinned checksum')
    return [row for batch in pq.ParquetFile(index).iter_batches(batch_size=128)
            for row in batch.to_pylist() if row['dataset'] == 'RE2-OB']


def resume(root, limit=90, retries=2, progress=print):
    """Download sequentially; recheck official hashes and atomically commit case manifests."""
    root = Path(root)
    if not 1 <= limit <= 90 or not 0 <= retries <= 3:
        raise ValueError('Invalid case limit or retry count')
    safety_check(root)
    try:
        samples, assessment = observe(65, 5, root)
    except (OSError, ValueError) as exc:
        raise RuntimeError('Sustained resource assessment unavailable') from exc
    if assessment['state'] != 'SAFE':
        raise RuntimeError('Sustained resource assessment blocked acquisition: ' + assessment['state'] + ' ' + ', '.join(assessment['reasons']))
    previous = samples[-1]
    def guarded_sample():
        nonlocal previous
        safety_check(root)
        current = sample(root)
        duration = current['monotonic'] - previous['monotonic']
        if duration <= 0 or current['oom_kills_since_boot'] > previous['oom_kills_since_boot']:
            raise RuntimeError('Resource guard detected invalid timing or a host OOM kill')
        swap_rate = max(0, current['swap_out_pages'] - previous['swap_out_pages']) * current['page_size'] / duration
        previous = current
        if swap_rate > 1024 ** 2:
            raise RuntimeError(f'Resource guard paused acquisition: swap-out {swap_rate:.0f} bytes/s')
    acquire({'path':'cases.parquet', 'size':INDEX_SIZE, 'lfs':{'oid':INDEX_SHA256}}, root)
    rows = sorted(verified_cases(root), key=lambda r:r['case'])[:limit]
    manifests = root / 'verified-manifests'; manifests.mkdir(exist_ok=True)
    for number, row in enumerate(rows, 1):
        case = row['case']; error = None
        for attempt in range(retries + 1):
            try:
                guarded_sample()
                entries = case_files(case)
                required = {'metrics.parquet', 'inject_time.txt'}
                if row.get('has_logs'): required.add('logs.parquet')
                if row.get('has_traces'): required.add('traces.parquet')
                if not required <= {e['path'].split('/')[-1] for e in entries}:
                    raise ValueError('Official case is missing required modalities')
                results = []
                for entry in entries:
                    guarded_sample()
                    results.append(acquire(entry, root))
                target = manifests / (case + '.json'); tmp = target.with_suffix('.json.tmp')
                tmp.write_text(json.dumps({'case':case,'revision':REVISION,'files':results}, indent=2) + '\n')
                os.replace(tmp, target)
                progress(f'{number}/{len(rows)} {case} verified')
                error = None; break
            except (OSError, TimeoutError) as exc:
                error = exc
                if attempt < retries: time.sleep(min(2**attempt, 4))
        if error: raise RuntimeError(f'{case} failed after {retries+1} attempts: {error}') from error
    return {'verified_cases':len(rows),'revision':REVISION,'manifest_dir':str(manifests)}
