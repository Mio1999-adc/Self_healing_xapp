"""Local management API with a narrowly scoped replacement operation."""
import os
import socket
import sys
import secrets
import hmac
import stat
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from fastapi.responses import FileResponse, JSONResponse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from orchestration.service_registry import snapshot
from orchestration.swarm_manager import SwarmManager
from orchestration.functional_health import collector_status, e2_nodes
from ran_manager.process_manager import RanManager
from resources.host_safety import sample
from registry.dependencies import configured_dependencies
from operations.executor import Executor, TARGET
from operations.store import ConflictError

app = FastAPI(title='Research environment management', version='0.1.0',
              description='Local research environment management; only listed operations are supported.')

executor = None
management_token = None

@app.on_event('startup')
def initialize_management():
    global executor, management_token
    directory = ROOT / '.runtime'
    directory.mkdir(exist_ok=True)
    path = directory / 'research-management-token'
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, 'r') as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise RuntimeError('Management token file must be owned by this user and private')
            management_token = handle.read().strip()
        if len(management_token) < 32:
            raise RuntimeError('Invalid management token file')
    else:
        management_token = secrets.token_urlsafe(32)
        with os.fdopen(fd, 'w') as handle:
            handle.write(management_token + '\n')
    executor = Executor(directory / 'research-operations.sqlite', pipeline_sample)


class OperationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: str
    target: str


def authorize(request: Request):
    host = request.headers.get('host', '')
    origin = request.headers.get('origin')
    if host not in ('127.0.0.1:8765', 'localhost:8765'):
        raise HTTPException(status_code=403, detail='Invalid local host')
    if origin and origin not in ('http://127.0.0.1:8765', 'http://localhost:8765'):
        raise HTTPException(status_code=403, detail='Invalid origin')
    supplied = request.headers.get('x-management-token', '')
    if not management_token or not hmac.compare_digest(supplied.encode('utf-8'), management_token.encode('utf-8')):
        raise HTTPException(status_code=401, detail='Management authorization required')


@app.post('/api/v1/operations', status_code=202)
def create_operation(body: OperationRequest, request: Request):
    authorize(request)
    if executor is None:
        raise HTTPException(status_code=503, detail='Operation manager unavailable')
    try:
        return executor.submit(body.action, body.target)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get('/api/v1/operations')
def list_operations(request: Request, limit: int = 50, offset: int = 0):
    authorize(request)
    try:
        return executor.store.list(limit, offset)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get('/api/v1/operations/{operation_id}')
def get_operation(operation_id: str, request: Request):
    authorize(request)
    record = executor.store.get(operation_id)
    if record is None:
        raise HTTPException(status_code=404, detail='Unknown operation')
    return record


def now():
    return datetime.now(timezone.utc).isoformat()


def ric_host():
    configured = os.environ.get('RIC_HOST_IP')
    if configured:
        return configured
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(('1.1.1.1', 80))
        return sock.getsockname()[0]


def observe(fn):
    try:
        return {'observed_at': now(), 'data': fn(), 'error': None}
    except Exception as exc:
        # Never return service configuration, traceback or secret values.
        return {'observed_at': now(), 'data': None, 'error': type(exc).__name__}


@app.get('/api/v1/platform/capabilities')
def capabilities():
    return {'orchestrator': 'docker-swarm', 'mode': 'limited-management',
            'mutating_operations': ['replace recommendation service'], 'event_stream': False,
            'resource_safety_gate_enforced': True,
            'note': 'A healthy process or container alone does not establish functional health.'}


@app.get('/api/v1/services')
def services():
    result = observe(snapshot)
    if result['error']:
        return JSONResponse(status_code=503, content=result)
    return result


@app.get('/api/v1/services/{component_id}')
def service(component_id: str):
    result = observe(snapshot)
    if result['error']:
        return JSONResponse(status_code=503, content=result)
    component = next((item for item in result['data'] if item['logical_id'] == component_id), None)
    if component is None:
        raise HTTPException(status_code=404, detail='Unknown project component')
    return {'observed_at': result['observed_at'], 'data': component}


@app.get('/api/v1/components')
def components():
    return services()


@app.get('/api/v1/dependencies')
def dependencies():
    return {'observed_at': now(), 'data': configured_dependencies(),
            'note': 'Configured relationships are not evidence of availability or failure causation.'}


@app.get('/api/v1/topology')
def topology():
    return {'observed_at': now(), 'services': observe(snapshot),
            'ran': observe(lambda: RanManager().status()),
            'dependencies': configured_dependencies()}


@app.get('/api/v1/ran/status')
def ran_status():
    process = observe(lambda: RanManager().status())
    nodes = observe(lambda: e2_nodes(ric_host()))
    collector = observe(lambda: collector_status(ric_host()))
    return {'process': process, 'e2_nodes': nodes, 'collector': collector,
            'note': 'Process identity, E2 connection and KPM readiness are independent observations.'}


@app.get('/api/v1/pipeline/kpm')
def kpm():
    result = observe(lambda: collector_status(ric_host()))
    if result['error']:
        return JSONResponse(status_code=503, content=result)
    return result


def pipeline_sample():
    manager = SwarmManager()
    tasks = [task for task in manager.list_tasks('ricresearch_steering')
             if task.get('DesiredState') == 'running' and task.get('Status', {}).get('State') == 'running']
    if len(tasks) != 1:
        raise RuntimeError('Expected one running recommendation service')
    cid = tasks[0]['Status']['ContainerStatus']['ContainerID']
    code = '''import json, urllib.request
urls={'collector':'http://ricresearch_xapp:18080/status', 'anomaly':'http://ricresearch_anomaly:8080/status', 'prediction':'http://ricresearch_prediction:8080/status', 'recommendation':'http://127.0.0.1:8080/status'}
print(json.dumps({name:json.load(urllib.request.urlopen(url,timeout=2)) for name,url in urls.items()}))'''
    result = manager.client.containers.get(cid).exec_run(['python', '-c', code])
    if result.exit_code:
        raise RuntimeError('Pipeline inspection failed')
    import json
    return json.loads(result.output)


@app.get('/api/v1/pipeline/status')
def pipeline_status():
    result = observe(pipeline_sample)
    if result['error']:
        return JSONResponse(status_code=503, content=result)
    return result


@app.get('/api/v1/platform/resources')
def resources():
    result = observe(sample)
    if result['error']:
        return JSONResponse(status_code=503, content=result)
    result['note'] = 'Single sample; this is not a sustained safety assessment.'
    return result


@app.get('/api/v1/platform/status')
def platform_status():
    return {'observed_at': now(), 'services': observe(snapshot),
            'ran': observe(lambda: RanManager().status()),
            'e2_nodes': observe(lambda: e2_nodes(ric_host())),
            'collector': observe(lambda: collector_status(ric_host())),
            'capabilities': capabilities()}


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(ROOT / "platform/frontend/index.html")
