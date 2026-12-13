"""Bounded, opt-in measurements for the project-owned Swarm services."""
import time
from pathlib import Path
from .swarm_manager import SwarmManager
from .service_registry import snapshot
from .functional_health import collector_status

def sample(manager=None, host=None):
    manager = manager or SwarmManager()
    rows=[]
    for item in snapshot(manager):
        cid=item.get('container_id')
        if not cid: continue
        try:
            stats=manager.client.containers.get(cid).stats(stream=False)
            cpu=stats.get('cpu_stats',{}); old=stats.get('precpu_stats',{})
            delta=cpu.get('cpu_usage',{}).get('total_usage',0)-old.get('cpu_usage',{}).get('total_usage',0)
            system=cpu.get('system_cpu_usage',0)-old.get('system_cpu_usage',0)
            item['cpu_percent']=(100.0*delta*cpu.get('online_cpus',1)/system) if system>0 else None
            item['memory_bytes']=stats.get('memory_stats',{}).get('usage')
            item['configured_resources']=manager.inspect_service(item['swarm_service_id'])['Spec']['TaskTemplate'].get('Resources',{})
            rows.append(item)
        except Exception as exc:
            item['error']=str(exc); rows.append(item)
    mem={}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key, _, value=line.partition(':')
        if key in ('MemAvailable','SwapFree','SwapTotal'): mem[key+'_kib']=int(value.split()[0])
    result={'time':time.time(),'services':rows,'host':mem}
    from ran_manager.process_manager import RanManager
    ran=RanManager().status()
    if ran:
        try:
            values=Path('/proc/'+str(ran['pid'])+'/stat').read_text().split()
            ran.update(cpu_ticks=int(values[13])+int(values[14]), rss_bytes=int(values[23])*__import__('os').sysconf('SC_PAGE_SIZE'))
        except (FileNotFoundError,ProcessLookupError):
            ran['error']='process exited while sampling'
    result['native_ran']=ran
    if host:
        try: result['kpm']=collector_status(host)
        except Exception as exc: result['kpm_error']=str(exc)
    return result
