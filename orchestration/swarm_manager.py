"""Docker SDK adapter restricted to services in the research stack."""
import docker
from .base import OrchestratorAdapter

class SwarmManager(OrchestratorAdapter):
    def __init__(self, client=None, stack='ricresearch'):
        self.client = client or docker.from_env()
        self.stack = stack
    def list_services(self):
        return self.client.services.list(filters={'label': 'com.docker.stack.namespace='+self.stack})
    def _service(self, service_id):
        service = self.client.services.get(service_id)
        if service.attrs.get('Spec', {}).get('Labels', {}).get('com.docker.stack.namespace') != self.stack:
            raise ValueError('Service is outside the research stack')
        return service
    def inspect_service(self, service_id):
        return self._service(service_id).attrs
    def list_tasks(self, service_id):
        return self._service(service_id).tasks()
    def inspect_task(self, task_id):
        task = self.client.api.inspect_task(task_id)
        self._service(task['ServiceID'])
        return task
    def scale_service(self, service_id, replicas):
        if replicas not in (0, 1): raise ValueError('Only singleton activation and deactivation are supported')
        return self._service(service_id).scale(replicas)
    def restart_service(self, service_id):
        service = self._service(service_id)
        current = service.attrs['Spec']['TaskTemplate'].get('ForceUpdate', 0)
        return service.update(force_update=current+1)
    def get_service_logs(self, service_id, tail=100):
        if isinstance(tail, bool) or not isinstance(tail, int) or not 1 <= tail <= 1000:
            raise ValueError('Log tail must be an integer between 1 and 1000')
        return self._service(service_id).logs(stdout=True, stderr=True, tail=tail)
    def get_container_stats(self, service_id):
        tasks = self.list_tasks(service_id)
        containers = [t.get('Status', {}).get('ContainerStatus', {}).get('ContainerID') for t in tasks if t.get('Status', {}).get('State') == 'running']
        return [self.client.containers.get(cid).stats(stream=False) for cid in containers if cid]
    def activate_service(self, service_id):
        return self.scale_service(service_id, 1)
    def deactivate_service(self, service_id):
        return self.scale_service(service_id, 0)
    def update_resources(self, service_id, nano_cpus=None, memory_bytes=None):
        if nano_cpus is not None and nano_cpus <= 0: raise ValueError('CPU limit must be positive')
        if memory_bytes is not None and memory_bytes <= 0: raise ValueError('Memory limit must be positive')
        from docker.types import Resources
        current = self._service(service_id).attrs['Spec']['TaskTemplate'].get('Resources', {})
        limits = current.get('Limits', {})
        reservations = current.get('Reservations', {})
        resource = Resources(cpu_limit=nano_cpus if nano_cpus is not None else limits.get('NanoCPUs'),
                             mem_limit=memory_bytes if memory_bytes is not None else limits.get('MemoryBytes'),
                             cpu_reservation=reservations.get('NanoCPUs'),
                             mem_reservation=reservations.get('MemoryBytes'))
        return self._service(service_id).update(resources=resource)
    def rollback_service(self, service_id):
        service = self._service(service_id)
        api = self.client.api
        # docker-py does not expose the rollback query on update_service.
        response = api._post_json(api._url('/services/{0}/update', service.id),
            data=service.attrs['Spec'], params={'version':service.version, 'rollback':'previous'})
        return api._result(response, json=True)
    def capture_resources(self, service_id):
        import copy
        return copy.deepcopy(self._service(service_id).attrs['Spec']['TaskTemplate'].get('Resources', {}))
    def restore_resources(self, service_id, previous):
        if not isinstance(previous, dict): raise ValueError('Expected a captured resource specification')
        service = self._service(service_id)
        return self.client.api.update_service(service.id, service.version,
            task_template={'Resources': previous}, fetch_current_spec=True)
