"""Build evidence-labeled structural snapshots without inferring communication."""
from datetime import datetime, timezone


def build_topology(components, configured_edges, host_id, host_node_id, observed_at=None):
    if not all(isinstance(value, str) and value for value in (host_id, host_node_id)):
        raise ValueError('Observed host and Swarm node identities are required')
    timestamp = observed_at or datetime.now(timezone.utc).isoformat()
    nodes = {host_id: {'id': host_id, 'kind': 'physical_host', 'evidence': 'local_host_identity'}}
    edges = []
    logical_seen, runtime_seen = set(), set()
    for item in components:
        logical = item.get('logical_id')
        if not logical or logical in logical_seen:
            raise ValueError('Logical component identities must be present and unique')
        logical_seen.add(logical)
        nodes[logical] = {'id': logical, 'kind': 'logical_component'}
        cid, task = item.get('container_id'), item.get('swarm_task_id')
        if cid:
            if cid in runtime_seen:
                raise ValueError('Runtime container identities must be unique')
            runtime_seen.add(cid)
            rid = 'container:' + cid
            nodes[rid] = {'id': rid, 'kind': 'container', 'task_id': task}
            edges.append({'source': logical, 'target': rid, 'relation': 'executes_as',
                          'category': 'structural', 'evidence': 'swarm_task_snapshot'})
            if item.get('node_id') == host_node_id:
                edges.append({'source': rid, 'target': host_id, 'relation': 'runs_on',
                              'category': 'resource', 'evidence': 'matching_swarm_node_id',
                              'interpretation': 'placement only; no interference or causality inferred'})
    for edge in configured_edges:
        source, target = edge['source'], edge['target']
        for ident in (source, target):
            nodes.setdefault(ident, {'id': ident, 'kind': 'configured_component', 'runtime_observed': False})
        edges.append({'source': source, 'target': target, 'relation': edge['relation'],
                      'category': 'configured_dependency', 'evidence': edge.get('evidence_source'),
                      'observed_communication': None, 'direction': edge.get('direction')})
    return {'observed_at': timestamp, 'nodes': list(nodes.values()), 'edges': edges}


def runtime_changes(previous, current):
    """Report differences between two complete snapshots; never infer initiator."""
    def indexed(items):
        result = {}
        for item in items:
            ident = item.get('logical_id')
            if not ident or ident in result:
                raise ValueError('Logical component identities must be present and unique')
            result[ident] = item
        return result
    old, new = indexed(previous), indexed(current)
    changes = []
    for ident in sorted(set(old) | set(new)):
        a, b = old.get(ident), new.get(ident)
        if a is None or b is None:
            changes.append({'component': ident, 'change': 'appeared' if a is None else 'absent',
                            'initiator': 'unattributed', 'requires_complete_snapshot': True})
            continue
        for field in ('swarm_service_id', 'swarm_task_id', 'container_id', 'desired_replicas'):
            if a.get(field) != b.get(field):
                changes.append({'component': ident, 'change': field, 'before': a.get(field),
                                'after': b.get(field), 'initiator': 'unattributed'})
    return changes
