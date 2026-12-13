"""Bounded, passive measurement and append-only experimental event recording."""
from datetime import datetime,timezone
import fcntl
import json
import math
import os
from pathlib import Path
import resource
import time


def event_record(experiment_id,episode_id,event_type,*,source_timestamp=None,monotonic_ns=None,clock_domain=None,provenance=None):
    if not all(isinstance(x,str) and x for x in (experiment_id,episode_id,event_type,provenance)):raise ValueError('Event identities and provenance required')
    if monotonic_ns is not None and (not isinstance(monotonic_ns,int) or monotonic_ns<0 or not clock_domain):raise ValueError('Monotonic time requires a clock domain')
    return {'schema_version':'evaluation-event-v1','experiment_id':experiment_id,'episode_id':episode_id,'event_type':event_type,
            'collected_at_utc':datetime.now(timezone.utc).isoformat(),'source_timestamp':source_timestamp,
            'monotonic_ns':monotonic_ns,'clock_domain':clock_domain,'provenance':provenance}


def event_duration(start,end):
    if any(not start.get(k) or start.get(k) != end.get(k) for k in ('experiment_id', 'episode_id')):raise ValueError('Events must belong to the same experiment and episode')
    if not start.get('clock_domain') or start.get('clock_domain')!=end.get('clock_domain') or start.get('monotonic_ns') is None or end.get('monotonic_ns') is None:raise ValueError('Comparable monotonic clock domains required')
    seconds=(end['monotonic_ns']-start['monotonic_ns'])/1e9
    if seconds<0:raise ValueError('Events out of order')
    return seconds


def append_jsonl(path,record,max_bytes=1024*1024):
    payload=(json.dumps(record,sort_keys=True,allow_nan=False)+'\n').encode()
    if len(payload)>max_bytes:raise ValueError('Record exceeds bound')
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('ab') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        try:f.write(payload);f.flush()
        finally:fcntl.flock(f,fcntl.LOCK_UN)


def atomic_summary(path,data):
    import tempfile
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.evaluation-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f:json.dump(data,f,indent=2,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
        os.link(temp,path)
    finally:os.unlink(temp)


def host_sample():
    """One read-only sample, no background polling or privileged APIs."""
    proc=Path('/proc');values={}
    for line in (proc/'meminfo').read_text().splitlines():
        p=line.split()
        if p and p[0].rstrip(':') in ('MemAvailable','SwapTotal','SwapFree'):values[p[0].rstrip(':')]=int(p[1])*1024
    vm={}
    for line in (proc/'vmstat').read_text().splitlines():
        p=line.split()
        if p[0] in ('pswpin','pswpout'):vm[p[0]]=int(p[1])
    rss=None;pss=None
    for line in (proc/'self/status').read_text().splitlines():
        if line.startswith('VmRSS:'):rss=int(line.split()[1])*1024
    try:
        for line in (proc/'self/smaps_rollup').read_text().splitlines():
            if line.startswith('Pss:'):pss=int(line.split()[1])*1024
    except OSError:pass
    return {'collected_at_utc':datetime.now(timezone.utc).isoformat(),'monotonic_ns':time.monotonic_ns(),
            'process_cpu_seconds':time.process_time(),'process_rss_bytes':rss,'process_pss_bytes':pss,
            'process_peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
            'host_available_memory_bytes':values.get('MemAvailable'),
            'host_swap_used_bytes':values.get('SwapTotal',0)-values.get('SwapFree',0),
            'host_swap_in_pages':vm.get('pswpin'),'host_swap_out_pages':vm.get('pswpout'),
            'source':'Linux /proc and getrusage; host swap counters are cumulative'}


class RuntimeProfiler:
    """One timed scope with a CPU or explicitly selected CUDA device."""
    def __init__(self,device='cpu'):
        self.device=device;self.measurement=None
    def __enter__(self):
        if self.device!='cpu':
            import torch
            self.cuda=torch.device(self.device)
            if self.cuda.type!='cuda' or not torch.cuda.is_available():raise RuntimeError('Requested CUDA device unavailable')
            torch.cuda.synchronize(self.cuda);torch.cuda.reset_peak_memory_stats(self.cuda)
        self.before=host_sample();self.start=time.perf_counter_ns();return self
    def __exit__(self,*args):
        gpu=None
        if self.device!='cpu':
            import torch
            torch.cuda.synchronize(self.cuda)
            gpu={'device':str(self.cuda),'allocated_peak_bytes':torch.cuda.max_memory_allocated(self.cuda),
                 'reserved_peak_bytes':torch.cuda.max_memory_reserved(self.cuda),'source':'PyTorch process allocator'}
        duration=(time.perf_counter_ns()-self.start)/1e9;after=host_sample()
        self.measurement={'duration_seconds':duration,'process_cpu_seconds':after['process_cpu_seconds']-self.before['process_cpu_seconds'],
                          'process_rss_bytes':after['process_rss_bytes'],'gpu':gpu,'before':self.before,'after':after}
    def results(self):
        if self.measurement is None:raise RuntimeError('Profiler has not completed')
        return self.measurement


class StageTimer:
    """Measure explicitly named synchronous stages with optional CUDA sync."""
    def __init__(self,device='cpu'):
        self.device=device;self.stages={}
    def measure(self,name):
        from contextlib import contextmanager
        if not isinstance(name,str) or not name:raise ValueError('Stage name required')
        @contextmanager
        def scope():
            if self.device!='cpu':
                import torch
                d=torch.device(self.device)
                if d.type!='cuda' or not torch.cuda.is_available():raise RuntimeError('Requested CUDA device unavailable')
                torch.cuda.synchronize(d)
            start=time.perf_counter_ns()
            try:yield
            finally:
                if self.device!='cpu':torch.cuda.synchronize(d)
                self.stages.setdefault(name,[]).append((time.perf_counter_ns()-start)/1e9)
        return scope()
