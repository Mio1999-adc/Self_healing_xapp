#!/usr/bin/env python3
"""Exercise restricted lifecycle calls on the disposable probe deployment only."""
import datetime
import importlib.util
import json
import pathlib
import time

root = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('backend', root / 'platform/backend/orchestration/kubernetes_client.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
b = m.KubernetesBackend({('ric-management', 'ric-sctp-probe')})
ns, name = 'ric-management', 'ric-sctp-probe'
report = {'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
try:
    deployment = b.apps.read_namespaced_deployment(name, ns)
    old_resources = deployment.spec.template.spec.containers[0].resources
    pods = [p for p in b.list_pods(ns).items if p.metadata.labels.get('app') == name and not p.metadata.deletion_timestamp]
    old = pods[0]
    report['original_pod'] = {'name': old.metadata.name, 'uid': old.metadata.uid}
    b.scale_deployment(ns, name, 1)
    b.replace_owned_pod(ns, name, old.metadata.name)
    start = time.monotonic()
    while time.monotonic() - start < 90:
        pods = [p for p in b.list_pods(ns).items if p.metadata.labels.get('app') == name and not p.metadata.deletion_timestamp]
        ready = [p for p in pods if p.metadata.uid != old.metadata.uid and any(c.type == 'Ready' and c.status == 'True' for c in (p.status.conditions or []))]
        if ready:
            report['replacement_pod'] = {'name': ready[0].metadata.name, 'uid': ready[0].metadata.uid, 'seconds': round(time.monotonic()-start, 2)}
            break
        time.sleep(2)
    else:
        raise TimeoutError('Replacement Pod did not become Ready')
    b.update_container_resources(ns, name, 'probe', {'cpu':'30m','memory':'32Mi'}, {'cpu':'200m','memory':'128Mi'})
    try:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            current = b.apps.read_namespaced_deployment(name, ns)
            resources = current.spec.template.spec.containers[0].resources
            if (resources.requests or {}).get('cpu') == '30m' and (current.status.observed_generation or 0) >= current.metadata.generation and (current.status.updated_replicas or 0) == 1 and (current.status.available_replicas or 0) == 1:
                report['resource_update'] = 'observed and available'
                break
            time.sleep(2)
        else:
            raise TimeoutError('Resource update did not become available')
    finally:
        # Restore only our disposable probe deployment even if verification fails.
        b.apps.patch_namespaced_deployment(name, ns, {'spec': {'template': {'spec': {'containers': [{'name': 'probe', 'resources': old_resources.to_dict()}]}}}})
        report['resource_restore'] = 'submitted'
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        current = b.apps.read_namespaced_deployment(name, ns)
        if current.spec.template.spec.containers[0].resources.to_dict() == old_resources.to_dict() and (current.status.observed_generation or 0) >= current.metadata.generation and (current.status.updated_replicas or 0) == 1 and (current.status.available_replicas or 0) == 1:
            report['resource_restore'] = 'observed and available'
            break
        time.sleep(2)
    else:
        raise TimeoutError('Resource restore did not become available')
    report['status'] = 'PASS'
except Exception as exc:
    report.update(status='FAIL', error=str(exc))
report['finished_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
path = root / 'results/ric-infrastructure/kubernetes/api-lifecycle.json'
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(report, indent=2)+'\n')
print(json.dumps(report, indent=2))
raise SystemExit(0 if report['status'] == 'PASS' else 1)
