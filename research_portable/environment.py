"""Collect a notebook-friendly environment report without modifying the environment."""
import importlib.metadata
import os
from pathlib import Path
import shutil
import socket
import sys
from datetime import datetime, timezone


def inspect(path='.'):
    result = {'observed_at':datetime.now(timezone.utc).isoformat(), 'python':sys.version,
              'executable':sys.executable, 'kernel_id':os.environ.get('JPY_SESSION_NAME'),
              'cwd':str(Path.cwd()), 'disk':shutil.disk_usage(path)._asdict(), 'packages':{}}
    for name in ('ipykernel','jupyterlab','pyarrow','numpy','torch','torch-geometric'):
        try: result['packages'][name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: result['packages'][name] = None
    try:
        result['memory'] = next(x for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:'))
    except (OSError, StopIteration): result['memory'] = None
    try:
        import torch
        result['cuda_available'] = bool(torch.cuda.is_available())
        result['gpus'] = [{'name':torch.cuda.get_device_name(i), 'total_memory':torch.cuda.get_device_properties(i).total_memory} for i in range(torch.cuda.device_count())]
    except ImportError:
        result['cuda_available'], result['gpus'] = None, []
    try:
        with socket.create_connection(('huggingface.co',443),timeout=5): result['source_connectivity'] = 'tcp_connection_succeeded'
    except OSError as exc: result['source_connectivity'] = 'unavailable: ' + str(exc)
    return result
