"""Small offline collectors; inputs are caller-supplied source observations."""
from datetime import datetime, timezone
import platform
import subprocess
import time
from .persistence import SCHEMA, stable_id


def utc():return datetime.now(timezone.utc).isoformat()


def emit(store,kind,payload,provenance):
    content={'kind':kind,'payload':payload,'provenance':provenance}
    record={'schema_version':SCHEMA,'record_id':stable_id(content),'record_type':kind,'experiment_id':store.experiment_id,'run_id':store.run_id,
            'provenance':provenance,'collected_at_utc':utc(),'payload':payload}
    store.append(record);return record


class ExperimentMetadataCollector:
    def __init__(self,store):self.store=store
    def capture(self,metadata,repo_dir='.'):
        def git(*args):
            try:return subprocess.check_output(['git','-C',str(repo_dir),*args],stderr=subprocess.DEVNULL,text=True,timeout=3).strip()
            except (OSError,subprocess.SubprocessError):return None
        info={'metadata':metadata,'git_commit':git('rev-parse','HEAD'),'git_status':git('status','--porcelain'),
              'python_version':platform.python_version(),'cpu':platform.processor() or platform.machine(),'captured_at_utc':utc()}
        return emit(self.store,'environment',info,'local runtime and caller metadata')


class TrainingCollector:
    def __init__(self,store,method):self.store=store;self.method=method
    def event(self,kind,**data):return emit(self.store,'training',{'method':self.method,'event':kind,**data},'research_ml.interactive')
    def epoch(self,**data):return self.event('epoch',**data)
    def checkpoint(self,path,kind,epoch,outcome='saved'):
        from pathlib import Path
        p=Path(path)
        return self.event('checkpoint',path=str(p),checkpoint_type=kind,epoch=epoch,outcome=outcome,file_size=p.stat().st_size if p.is_file() else None)


def collect_calibration(store,method,operation,*,reference_partition,configuration=None,reference_count=None):
    if reference_partition not in ('train','validation'):raise ValueError('Calibration requires training or validation data')
    start=utc();clock=time.perf_counter();result=operation();duration=time.perf_counter()-clock
    record=emit(store,'calibration',{'method':method,'start_utc':start,'completion_utc':utc(),'duration_seconds':duration,
        'reference_partition':reference_partition,'reference_count':reference_count,'configuration':configuration,'outcome':'success'},'caller calibration operation')
    return result,record


class FaultEventAdapter:
    def __init__(self,store):self.store=store
    def record(self,source,event_type,episode_id,provenance):
        if not episode_id or not event_type or not provenance:raise ValueError('Event identity and provenance required')
        return emit(self.store,'fault_event',{'episode_id':episode_id,'event_type':event_type,'source_record':source},provenance)


class RecoveryEventAdapter:
    def operation_store_record(self, source, episode_id):
        required=('id','type','component','state','created_at')
        if any(not source.get(k) for k in required):raise ValueError('Invalid OperationStore record')
        functional=source.get('functional') or {}
        evidence={'operation_id':source['id'],'action':source['type'],'logical_component_id':source['component'],
                  'state':source['state'],'requested_at':source['created_at'],'started_at':source.get('started_at'),
                  'completed_at':source.get('completed_at'),'previous_runtime_id':source.get('previous_identity'),
                  'new_runtime_id':source.get('new_identity'),'infrastructure':source.get('infrastructure'),
                  'functional':functional,'error':source.get('error'),
                  'functional_verification':'REPORTED_BY_SOURCE' if functional else 'UNKNOWN'}
        return self.record(evidence,'operation_snapshot',episode_id,'platform/backend/operations/store.py')

    def __init__(self,store):self.store=store
    def record(self,source,event_type,episode_id,provenance):
        if not episode_id or not event_type or not provenance:raise ValueError('Event identity and provenance required')
        return emit(self.store,'recovery_event',{'episode_id':episode_id,'event_type':event_type,'source_record':source,
             'functional_recovery':'UNKNOWN unless independently verified'},provenance)


class ServiceQualityAdapter:
    def telemetry_session_observation(self, source):
        if not isinstance(source,dict) or not isinstance(source.get('observed_at'),str):raise ValueError('Invalid SessionStore observation')
        return self.record(source,'telemetry','platform/backend/telemetry/session_store.py')

    def __init__(self,store):self.store=store
    def record(self,source,observation_type,provenance):
        if observation_type not in ('kpm','processing','communication','health','latency','telemetry'):raise ValueError('Unsupported observation type')
        return emit(self.store,'service_quality',{'observation_type':observation_type,'source_record':source,
             'exact_message_loss':'UNSUPPORTED_BY_SOURCE without message lineage'},provenance)
