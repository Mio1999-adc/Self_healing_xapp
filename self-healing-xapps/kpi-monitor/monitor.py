import json
from pathlib import Path
import os
import signal
import threading
import time
import urllib.request
import uuid
import math
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from lib.xAppBase import xAppBase


def now():
    return datetime.now(timezone.utc).isoformat()


class Status:
    def __init__(self):
        self.lock = threading.RLock()
        self.data = {'instance_id': os.environ.get('XAPP_INSTANCE_ID', 'kpi-monitor'),
                     'node': os.environ.get('E2_NODE_ID', 'gnbd_001_001_00019b_0'),
                     'process_alive': True, 'rmr_ready': False, 'subscription_state': 'starting',
                     'functional_state': 'STARTING', 'subscription_id': None, 'retry_count': 0,
                     'indications_received': 0, 'decoded_indications': 0, 'decode_errors': 0,
                     'events_published': 0, 'events_rejected': 0, 'events_evicted': 0,
                     'event_requests_succeeded': 0, 'event_requests_failed': 0,
                     'last_indication_at': None, 'last_indication_monotonic': None, 'last_error': None}

    def set(self, **values):
        with self.lock:
            self.data.update(values)

    def increment(self, name):
        with self.lock:
            self.data[name] += 1

    def snapshot(self):
        with self.lock:
            data = dict(self.data)
        last = data.pop('last_indication_monotonic')
        max_age = float(os.environ.get('READINESS_MAX_AGE_SECONDS', '15'))
        data['ready'] = bool(data['rmr_ready'] and data['subscription_state'] == 'active' and last is not None and time.monotonic() - last <= max_age)
        if data['functional_state'] == 'ACTIVE' and not data['ready']:
            data['functional_state'] = 'DEGRADED'
        return data


state = Status()

# The HTTP interface exposes a bounded, in-memory sequence of actual decoded
# samples. Consumers poll independently; a failed consumer cannot block RMR.
event_lock = threading.Lock()
measurement_events = deque(maxlen=256)
runtime_id = str(uuid.uuid4())
event_sequence = 0


def publish_measurements(node, subscription, measurements, received):
    global event_sequence
    with event_lock:
        for name, values in measurements.items():
            if not isinstance(name, str) or not isinstance(values, (list, tuple)):
                state.increment('events_rejected')
                continue
            for value in values:
                if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
                    state.increment('events_rejected')
                    continue
                event_sequence += 1
                if len(measurement_events) == measurement_events.maxlen:
                    state.increment('events_evicted')
                measurement_events.append({'schema_version': '1.0',
                    'event_id': f'{runtime_id}:{event_sequence}',
                    'source_component_id': 'xapp:kpi-monitor:001',
                    'source_runtime_id': runtime_id, 'e2_node_id': node,
                    'cell_id': None, 'subscription_id': state.snapshot()['subscription_id'],
                    'indication_subscription_id': subscription,
                    'measurement_name': name, 'measurement_value': value,
                    'measurement_unit': None, 'source_timestamp': None,
                    'received_timestamp': received, 'published_timestamp': now(),
                    'sequence_number': event_sequence, 'valid': True,
                    'data_quality': 'decoded'})
                state.increment('events_published')


def journal_write(value):
    path = os.environ.get('SUBSCRIPTION_JOURNAL')
    if not path:
        return
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix('.tmp')
    with tmp.open('w') as stream:
        json.dump(value, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, target)
    fd = os.open(target.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def journal_read():
    path = os.environ.get('SUBSCRIPTION_JOURNAL')
    if not path or not Path(path).exists():
        return None
    with open(path) as stream:
        return json.load(stream)


def journal_clear():
    journal_write({'state': 'empty'})


def reconcile_journal(app):
    # An interrupted request has an unknown outcome. Fail closed until an
    # operator reconciles it, instead of risking duplicate subscriptions.
    try:
        previous = journal_read()
    except (OSError, ValueError) as exc:
        state.set(functional_state='FAILED', subscription_state='failed', last_error='invalid subscription journal: '+str(exc))
        return False
    if not previous or previous.get('state') == 'empty':
        return True
    if previous.get('state') != 'active' or not previous.get('subscription_id'):
        state.set(functional_state='FAILED', subscription_state='failed', last_error='ambiguous prior subscription; operator reconciliation required')
        return False
    while True:
        try:
            _, _, status = app.subscriber.UnSubscribe(previous['subscription_id'])
            if status not in (204, 404):
                raise RuntimeError('subscription deletion not confirmed: '+str(status))
            journal_clear()
            return True
        except Exception as exc:
            if getattr(exc, 'status', None) == 404:
                journal_clear()
                return True
            state.set(functional_state='RECONNECTING', subscription_state='cleanup_pending', last_error=str(exc))
            time.sleep(5)


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/events':
            with event_lock:
                data = {'events': list(measurement_events), 'capacity': measurement_events.maxlen,
                        'published_count': event_sequence, 'runtime_id': runtime_id}
            encoded = json.dumps(data).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            try:
                self.wfile.write(encoded)
                state.increment('event_requests_succeeded')
            except (BrokenPipeError, ConnectionResetError):
                state.increment('event_requests_failed')
            return
        data = state.snapshot()
        if self.path not in ('/healthz', '/readyz', '/status'):
            self.send_error(404)
            return
        code = 200 if self.path != '/readyz' or data['ready'] else 503
        encoded = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(encoded)))
        self.end_headers()
        try:
            self.wfile.write(encoded)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


class KpiMonitor(xAppBase):
    def on_indication_received(self):
        state.increment('indications_received')

    def on_decode_error(self, exc):
        state.increment('decode_errors')
        state.set(last_error=str(exc))

    def indication(self, node, subscription, header, message):
        started = time.monotonic()
        try:
            header = self.e2sm_kpm.extract_hdr_info(header)
            data = self.e2sm_kpm.extract_meas_data(message)
            received = now()
            state.increment('decoded_indications')
            state.set(last_indication_at=received, last_indication_monotonic=time.monotonic(), last_error=None, functional_state='ACTIVE')
            publish_measurements(node, subscription, data.get('measData', {}), received)
            print(json.dumps({'event': 'kpm_indication', 'received_at': received, 'node': node,
                              'subscription': subscription, 'collection_start': str(header.get('colletStartTime')),
                              'measurements': data.get('measData', {}), 'granularity_ms': data.get('granulPeriod'),
                              'callback_ms': round((time.monotonic() - started) * 1000, 3)}, default=str), flush=True)
        except Exception as exc:
            self.on_decode_error(exc)
            print(json.dumps({'event': 'indication_error', 'error': str(exc)}), flush=True)

    @xAppBase.start_function
    def start(self, node, metrics):
        # Do not retry ambiguous requests: the server may have created a subscription
        # despite a lost response. Only HTTP 503 confirms this RIC rejected the request.
        from ricxappframe.subsclient.rest import ApiException
        limit = int(os.environ.get('SUBSCRIPTION_MAX_ATTEMPTS', '12'))
        attempt, was_disconnected, active_since = 0, False, None
        while self.running:
            if state.snapshot()['subscription_state'] not in ('active', 'disconnected', 'cleanup_pending'):
                try:
                    with urllib.request.urlopen(os.environ.get('E2_STATE_URL', 'http://10.0.2.11:3800/v1/nodeb/states'), timeout=3) as response:
                        nodes = json.load(response)
                    connected = any(n.get('inventoryName') == node and n.get('connectionStatus') == 'CONNECTED' for n in nodes)
                except Exception as exc:
                    state.set(functional_state='DEGRADED', last_error='E2 registry unavailable: ' + str(exc))
                    time.sleep(3)
                    continue
                if not connected:
                    state.set(functional_state='WAITING_FOR_E2', subscription_state='waiting_for_e2')
                    time.sleep(3)
                    continue
            if state.snapshot()['subscription_state'] in ('active', 'disconnected', 'cleanup_pending'):
                try:
                    with urllib.request.urlopen(os.environ.get('E2_STATE_URL', 'http://10.0.2.11:3800/v1/nodeb/states'), timeout=3) as response:
                        nodes = json.load(response)
                    connected = any(n.get('inventoryName') == node and n.get('connectionStatus') == 'CONNECTED' for n in nodes)
                except Exception as exc:
                    state.set(functional_state='DEGRADED', last_error='E2 registry unavailable: ' + str(exc))
                    time.sleep(3)
                    continue
                if not connected:
                    state.set(subscription_state='disconnected', functional_state='WAITING_FOR_E2', last_indication_monotonic=None)
                    was_disconnected = True
                    time.sleep(3)
                    continue
                if not was_disconnected:
                    with state.lock:
                        last = state.data['last_indication_monotonic']
                    freshness_start = max(active_since or time.monotonic(), last or 0)
                    if time.monotonic() - freshness_start < float(os.environ.get('SUBSCRIPTION_STALE_SECONDS', '30')):
                        time.sleep(3)
                        continue
                    # A successful REST response is not enough: the route or
                    # shared subscription may have disappeared during rollout.
                    state.set(functional_state='DEGRADED', last_error='No recent decoded indications; checking subscription')
                    was_disconnected = True
                # A new subscription is permitted only when deletion of the old
                # subscription is confirmed, to avoid duplicate subscriptions.
                state.set(subscription_state='cleanup_pending', functional_state='RECONNECTING', last_indication_monotonic=None)
                try:
                    ids = {obj.subscription_id for obj in list(self.my_subscriptions.values())}
                    for subscription_id in ids:
                        _, _, status = self.subscriber.UnSubscribe(subscription_id)
                        if status not in (204, 404):
                            raise RuntimeError('subscription deletion not confirmed: ' + str(status))
                    self.my_subscriptions.clear()
                except Exception as exc:
                    if getattr(exc, 'status', None) != 404:
                        state.set(last_error='subscription cleanup: ' + str(exc))
                        time.sleep(5)
                        continue
                    self.my_subscriptions.clear()
                journal_clear()
                was_disconnected = False
                attempt = 0
                state.set(subscription_id=None)
            if attempt >= limit:
                state.set(subscription_state='waiting_for_e2', functional_state='DEGRADED')
                time.sleep(float(os.environ.get('SUBSCRIPTION_BURST_PAUSE_SECONDS', '30')))
                attempt = 0
                continue
            attempt += 1
            try:
                state.set(subscription_state='pending', functional_state='SUBSCRIBING', retry_count=attempt)
                journal_write({'state':'pending', 'node':node})
                self.e2sm_kpm.subscribe_report_service_style_1(node, 1000, metrics, 100, self.indication)
                active_since = time.monotonic()
                ids = {obj.subscription_id for obj in list(self.my_subscriptions.values())}
                if len(ids) != 1:
                    raise RuntimeError('subscription response did not provide a unique ID')
                journal_write({'state':'active', 'subscription_id':next(iter(ids)), 'node':node})
                state.set(subscription_state='active', functional_state='SUBSCRIBING', subscription_id=next(iter(ids)), last_error=None)
                attempt = 0
            except ApiException as exc:
                state.set(subscription_state='retrying', functional_state='DEGRADED', last_error=str(exc))
                print(json.dumps({'event': 'subscription_error', 'attempt': attempt, 'status': exc.status}), flush=True)
                if exc.status == 503:
                    journal_clear()
                if exc.status != 503:
                    state.set(subscription_state='failed', functional_state='FAILED')
                    return
                time.sleep(min(2 ** min(attempt, 4), 15))
            except Exception as exc:
                state.set(subscription_state='failed', functional_state='FAILED', last_error=str(exc))
                return


if __name__ == '__main__':
    health = ThreadingHTTPServer(('0.0.0.0', int(os.environ.get('HEALTH_PORT', '8080'))), HealthHandler)
    threading.Thread(target=health.serve_forever, daemon=True).start()
    app = KpiMonitor('', 8092, 4562)
    state.set(rmr_ready=True)
    app.e2sm_kpm.set_ran_func_id(int(os.environ.get('RAN_FUNCTION_ID', '2')))
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGQUIT):
        signal.signal(sig, app.signal_handler)
    if not reconcile_journal(app):
        while True:
            time.sleep(30)
    app.start(state.snapshot()['node'], os.environ.get('KPM_METRICS', 'DRB.UEThpDl').split(','))
