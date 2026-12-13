"""Map durable logical component names to observed Swarm runtime identities."""
from .swarm_manager import SwarmManager

COMPONENTS = {name: ('xapp:kpi-monitor:001' if name == 'xapp' else 'ric:'+name+':001')
              for name in ('e2term','e2mgr','submgr','dbaas','appmgr','rtmgr','xapp')}
COMPONENTS.update({'anomaly': 'xapp:anomaly-detection:001',
                   'prediction': 'xapp:load-prediction:001',
                   'steering': 'xapp:traffic-steering:001'})

def snapshot(manager=None):
    manager = manager or SwarmManager()
    result = []
    for service in manager.list_services():
        short = service.name.removeprefix(manager.stack+'_')
        if short not in COMPONENTS: continue
        tasks = [t for t in service.tasks() if t.get('DesiredState') == 'running']
        task = tasks[0] if tasks else {}
        status = task.get('Status', {})
        result.append({'logical_id':COMPONENTS[short], 'service_name':service.name,
                       'swarm_service_id':service.id, 'swarm_task_id':task.get('ID'),
                       'container_id':status.get('ContainerStatus',{}).get('ContainerID'),
                       'node_id':task.get('NodeID'), 'runtime_state':status.get('State'),
                       'desired_replicas':service.attrs['Spec']['Mode']['Replicated']['Replicas']})
    return result
