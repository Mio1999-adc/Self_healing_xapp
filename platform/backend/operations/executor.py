"""Serialized, audited recommendation-service replacement with fail-closed verification."""
import threading
import time

from operations.store import OperationStore
from resources.host_safety import observe
from orchestration.service_registry import snapshot
from orchestration.swarm_manager import SwarmManager

TARGET = 'xapp:traffic-steering:001'


class Executor:
    def __init__(self, path, pipeline, safety_observe=observe, manager_factory=SwarmManager,
                 registry=snapshot, timeout=180, interval=2):
        self.store = OperationStore(path)
        self.pipeline = pipeline
        self.safety_observe = safety_observe
        self.manager_factory = manager_factory
        self.registry = registry
        self.timeout = timeout
        self.interval = interval
        self.store.mark_interrupted_after_restart()

    def submit(self, action, target):
        if action != 'replace' or target != TARGET:
            raise ValueError('Only recommendation-service replacement is currently supported')
        record = self.store.create(action, target, 'local-api', {})
        thread = threading.Thread(target=self._run, args=(record['id'],), daemon=True)
        try:
            thread.start()
        except Exception:
            self.store.transition(record['id'], 'FAILED', error='Could not start operation worker')
            raise
        return record

    def _run(self, ident):
        applied = False
        try:
            self.store.transition(ident, 'VALIDATING')
            _, safety = self.safety_observe(duration=65, interval=5)
            if safety.get('state') != 'SAFE':
                self.store.transition(ident, 'BLOCKED', safety=safety,
                                      error='Sustained host safety assessment was not SAFE')
                return
            manager = self.manager_factory()
            targets = [item for item in self.registry(manager) if item['logical_id'] == TARGET]
            if len(targets) != 1 or targets[0]['runtime_state'] != 'running' or targets[0]['desired_replicas'] != 1:
                self.store.transition(ident, 'BLOCKED', safety=safety, error='Target is not a single running service')
                return
            before = targets[0]
            prior_task = before['swarm_task_id']
            if not prior_task:
                self.store.transition(ident, 'BLOCKED', safety=safety, error='Target has no observed task identity')
                return
            # Recheck immediately before Docker update to avoid overwriting an external change.
            current = [item for item in self.registry(manager) if item['logical_id'] == TARGET]
            if len(current) != 1 or current[0]['swarm_task_id'] != prior_task or current[0]['desired_replicas'] != 1:
                self.store.transition(ident, 'BLOCKED', safety=safety, error='Target changed during validation')
                return
            self.store.transition(ident, 'EXECUTING', safety=safety, previous_identity=prior_task)
            applied = True  # A submitted update may have an ambiguous outcome on transport failure.
            manager.restart_service(before['swarm_service_id'])
            self.store.transition(ident, 'VERIFYING')
            start = time.monotonic()
            first_output = None
            new_task = None
            infra_seconds = None
            while time.monotonic() - start < self.timeout:
                try:
                    entries = [item for item in self.registry(manager) if item['logical_id'] == TARGET]
                    item = entries[0] if len(entries) == 1 else {}
                    if item.get('runtime_state') == 'running' and item.get('swarm_task_id') not in (None, prior_task):
                        if new_task != item['swarm_task_id']:
                            new_task, first_output = item['swarm_task_id'], None
                            infra_seconds = round(time.monotonic() - start, 3)
                        data = self.pipeline()
                        recommendation = data['recommendation']
                        collector = data['collector']
                        count = recommendation.get('output_count')
                        if isinstance(count, int) and recommendation.get('ready') and collector.get('ready'):
                            if first_output is None:
                                first_output = count
                            elif count > first_output:
                                verified = [entry for entry in self.registry(manager) if entry['logical_id'] == TARGET]
                                if len(verified) != 1 or verified[0]['swarm_task_id'] != new_task or verified[0]['runtime_state'] != 'running':
                                    first_output = None
                                    continue
                                self.store.transition(ident, 'SUCCEEDED', new_identity=new_task,
                                    infrastructure={'running': True, 'replacement_seconds': infra_seconds},
                                    functional={'collector_ready': True, 'recommendation_ready': True,
                                                'initial_outputs': first_output, 'later_outputs': count,
                                                'restoration_seconds': round(time.monotonic() - start, 3),
                                                'limitation': 'Output advancement does not independently prove full event lineage.'})
                                return
                except Exception:
                    pass  # Transient observations are retried, never interpreted as success.
                time.sleep(self.interval)
            self.store.transition(ident, 'TIMED_OUT', new_identity=new_task,
                                  infrastructure={'running': new_task is not None, 'replacement_seconds': infra_seconds},
                                  functional={'verified': False}, error='Functional verification timed out')
        except Exception as exc:
            record = self.store.get(ident)
            if record and record['state'] in ('QUEUED', 'VALIDATING', 'EXECUTING', 'VERIFYING'):
                self.store.transition(ident, 'FAILED', error=('Outcome may be ambiguous; inspect Docker. ' if applied else '') + type(exc).__name__)
