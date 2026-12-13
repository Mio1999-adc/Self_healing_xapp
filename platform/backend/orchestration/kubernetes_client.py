"""Explicitly scoped Kubernetes operations; no cluster-wide write operations."""


class KubernetesBackend:
    def __init__(self, allowed_workloads=None, core=None, apps=None, watch_factory=None):
        self.allowed_workloads = frozenset(allowed_workloads or ())
        if core is None or apps is None:
            from kubernetes import client, config, watch
            try:
                config.load_incluster_config()
            except config.ConfigException:
                config.load_kube_config()
            core = client.CoreV1Api()
            apps = client.AppsV1Api()
            watch_factory = watch.Watch
        self.core, self.apps, self.watch_factory = core, apps, watch_factory

    def _allow(self, namespace, workload):
        if (namespace, workload) not in self.allowed_workloads:
            raise PermissionError('Workload is not explicitly allowed')

    def get_cluster_status(self):
        return self.list_nodes()

    def list_nodes(self):
        return self.core.list_node()

    def list_namespaces(self):
        return self.core.list_namespace()

    def list_deployments(self, namespace):
        return self.apps.list_namespaced_deployment(namespace)

    def list_pods(self, namespace):
        return self.core.list_namespaced_pod(namespace)

    def get_pod_status(self, namespace, pod_name):
        return self.core.read_namespaced_pod_status(pod_name, namespace)

    def get_pod_logs(self, namespace, pod_name, tail_lines=100):
        if not 1 <= tail_lines <= 1000:
            raise ValueError('tail_lines must be 1..1000')
        return self.core.read_namespaced_pod_log(pod_name, namespace, tail_lines=tail_lines)

    def list_services(self, namespace):
        return self.core.list_namespaced_service(namespace)

    def list_events(self, namespace):
        return self.core.list_namespaced_event(namespace)

    def watch_events(self, namespace, timeout_seconds=30):
        if not 1 <= timeout_seconds <= 60:
            raise ValueError('timeout_seconds must be 1..60')
        return self.watch_factory().stream(self.core.list_namespaced_event, namespace, timeout_seconds=timeout_seconds)

    def scale_deployment(self, namespace, name, replicas):
        self._allow(namespace, name)
        if not isinstance(replicas, int) or isinstance(replicas, bool) or not 0 <= replicas <= 3:
            raise ValueError('replicas must be an integer in 0..3')
        return self.apps.patch_namespaced_deployment_scale(name, namespace, {'spec': {'replicas': replicas}})

    def update_container_resources(self, namespace, name, container, requests, limits):
        self._allow(namespace, name)
        # Restrict modifications to an existing named container and CPU/memory.
        if not container or not isinstance(requests, dict) or not isinstance(limits, dict):
            raise ValueError('container and resource maps are required')
        if set(requests) != {'cpu', 'memory'} or set(limits) != {'cpu', 'memory'}:
            raise ValueError('both CPU and memory requests and limits are required')
        def bounded(value, suffix, low, high):
            if not isinstance(value, str) or not value.endswith(suffix) or not value[:-len(suffix)].isdigit():
                raise ValueError('use integer millicpu and Mi quantities')
            amount = int(value[:-len(suffix)])
            if not low <= amount <= high:
                raise ValueError('resource quantity outside allowed bounds')
            return amount
        for field, suffix, low, high in [('cpu', 'm', 10, 4000), ('memory', 'Mi', 16, 8192)]:
            if bounded(requests[field], suffix, low, high) > bounded(limits[field], suffix, low, high):
                raise ValueError('request exceeds limit')
        deployment = self.apps.read_namespaced_deployment(name, namespace)
        if container not in {item.name for item in deployment.spec.template.spec.containers}:
            raise ValueError('container not found in allowed deployment')
        body = {'spec': {'template': {'spec': {'containers': [
            {'name': container, 'resources': {'requests': requests, 'limits': limits}}
        ]}}}}
        return self.apps.patch_namespaced_deployment(name, namespace, body)

    def replace_owned_pod(self, namespace, deployment_name, pod_name):
        self._allow(namespace, deployment_name)
        # Do not accept a caller-supplied pod name without verifying ownership.
        pod = self.core.read_namespaced_pod(pod_name, namespace)
        owners = pod.metadata.owner_references or []
        rs_refs = [o for o in owners if o.kind == 'ReplicaSet' and o.controller]
        if len(rs_refs) != 1:
            raise ValueError('Pod is not controlled by a ReplicaSet')
        rs = self.apps.read_namespaced_replica_set(rs_refs[0].name, namespace)
        deployment = self.apps.read_namespaced_deployment(deployment_name, namespace)
        if rs.metadata.uid != rs_refs[0].uid or not any(o.kind == 'Deployment' and o.name == deployment_name and o.uid == deployment.metadata.uid and o.controller for o in (rs.metadata.owner_references or [])):
            raise ValueError('Pod does not belong to the allowed Deployment')
        return self.core.delete_namespaced_pod(pod_name, namespace, body={'preconditions': {'uid': pod.metadata.uid}})
