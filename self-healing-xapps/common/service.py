"""Internal polling-based research services; no O-RAN xApp registration claimed."""
import json
import os
import socket
import threading
import time
import urllib.request
import uuid
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from algorithms import analysis_result_valid, anomaly, measurement_valid, predict, steering

ROLE = os.environ['ROLE']
if ROLE not in ('anomaly-detection', 'load-prediction', 'traffic-steering'):
    raise ValueError('Invalid ROLE')
PORT = int(os.environ.get('PORT', '8080'))
FRESH = float(os.environ.get('FRESH_SECONDS', '15'))
WINDOW = int(os.environ.get('HISTORY_WINDOW', '20'))
MIN_SAMPLES = int(os.environ.get('MIN_SAMPLES', '5'))
THRESHOLD = float(os.environ.get('ANOMALY_THRESHOLD', '3'))
HORIZON = float(os.environ.get('PREDICTION_HORIZON_SECONDS', '1'))
if not (1 <= PORT <= 65535 and 2 <= FRESH <= 3600 and
        2 <= MIN_SAMPLES <= WINDOW <= 256 and 0 < THRESHOLD <= 100 and 0 < HORIZON <= 3600):
    raise ValueError('Invalid port or freshness threshold')
URLS = [u for u in os.environ.get('INPUT_URLS', '').split(',') if u]
if len(URLS) != (2 if ROLE == 'traffic-steering' else 1):
    raise ValueError('Invalid dependency endpoints')
RUNTIME = str(uuid.uuid4())
LOCK = threading.RLock()
OUTPUTS = deque(maxlen=256)
SEEN = deque(maxlen=1024)
SEEN_SET = set()
HISTORY = {}
UPSTREAM = [{}, {}]
METRICS = {'input_count': 0, 'valid_input_count': 0, 'invalid_input_count': 0,
           'processed_count': 0, 'output_count': 0, 'processing_error_count': 0,
           'dependency_error_count': 0, 'last_input_at': None, 'last_output_at': None,
           'last_processing_ms': None, 'functional_state': 'STARTING'}
LAST_INPUT = 0.0
LAST_OUTPUT = 0.0
DEPENDENCIES = [False] * len(URLS)


def now(): return datetime.now(timezone.utc).isoformat()


def new_id(): return f'{RUNTIME}:{uuid.uuid4()}'


def seen(event_id):
    if event_id in SEEN_SET: return True
    if len(SEEN) == SEEN.maxlen: SEEN_SET.discard(SEEN[0])
    SEEN.append(event_id)
    SEEN_SET.add(event_id)
    return False


def age_of(timestamp):
    try: return max(0.0, (datetime.now(timezone.utc) - datetime.fromisoformat(timestamp)).total_seconds())
    except (TypeError, ValueError): return float('inf')


def process_measurement(e):
    global LAST_INPUT, LAST_OUTPUT
    started = time.monotonic()
    with LOCK:
        if seen(e.get('event_id')): return
        METRICS['input_count'] += 1
        if not measurement_valid(e) or age_of(e.get('received_timestamp')) > FRESH:
            METRICS['invalid_input_count'] += 1
            METRICS['functional_state'] = 'INVALID_INPUT'
            return
        METRICS['valid_input_count'] += 1
        if LAST_INPUT and time.monotonic() - LAST_INPUT > FRESH:
            HISTORY.clear()
        LAST_INPUT = time.monotonic()
        METRICS['last_input_at'] = now()
        key = (e.get('e2_node_id'), e.get('cell_id'), e['measurement_name'], e.get('measurement_unit'))
        if key not in HISTORY:
            if len(HISTORY) >= 32: del HISTORY[next(iter(HISTORY))]
            HISTORY[key] = deque(maxlen=WINDOW)
        h = HISTORY[key]
        value = e['measurement_value']
        output = {'schema_version':'1.0', 'result_id':new_id(), 'source_measurement_event_id':e['event_id'],
                  'source_measurement_event_ids':[e['event_id']], 'measurement_name':e['measurement_name'],
                  'e2_node_id':e.get('e2_node_id'), 'cell_id':e.get('cell_id'),
                  'observed_value':value, 'input_fresh':True, 'processed_at':now(),
                  'source_component_id':f'xapp:{ROLE}:001', 'source_runtime_id':RUNTIME}
        if ROLE == 'anomaly-detection':
            output.update(anomaly(value, [sample[1] for sample in h], minimum=MIN_SAMPLES, threshold=THRESHOLD))
            output.update(algorithm='rolling-z-score', window_size=len(h))
            h.append((e['event_id'], value))
        else:
            h.append((e['event_id'], value))
            output['source_measurement_event_ids'] = [sample[0] for sample in h]
            output.update(predict([sample[1] for sample in h], minimum=MIN_SAMPLES))
            output.update(algorithm='moving-average', available_sample_count=len(h), prediction_horizon_seconds=HORIZON)
        output['processing_duration_ms'] = round((time.monotonic()-started)*1000, 3)
        OUTPUTS.append(output)
        LAST_OUTPUT = time.monotonic()
        METRICS.update(processed_count=METRICS['processed_count']+1, output_count=METRICS['output_count']+1,
                       last_output_at=now(), last_processing_ms=output['processing_duration_ms'],
                       functional_state='ACTIVE' if output['valid'] else 'INSUFFICIENT_DATA')


def process_steering(index, e):
    global LAST_INPUT, LAST_OUTPUT
    with LOCK:
        expected = ('xapp:anomaly-detection:001', 'xapp:load-prediction:001')[index]
        if not analysis_result_valid(e, expected):
            METRICS['input_count'] += 1
            METRICS['invalid_input_count'] += 1
            METRICS['functional_state'] = 'INVALID_INPUT'
            METRICS['last_error'] = 'invalid upstream result contract'
            return
        result_id = e.get('result_id')
        if not result_id or seen(result_id): return
        METRICS['input_count'] += 1
        key = e.get('source_measurement_event_id')
        if not key or age_of(e.get('processed_at')) > FRESH:
            METRICS['invalid_input_count'] += 1
            return
        METRICS['valid_input_count'] += 1
        METRICS['last_input_at'] = now()
        if LAST_INPUT and time.monotonic() - LAST_INPUT > FRESH:
            UPSTREAM[0].clear()
            UPSTREAM[1].clear()
        LAST_INPUT = time.monotonic()
        UPSTREAM[index][key] = e
        if len(UPSTREAM[index]) > 256: del UPSTREAM[index][next(iter(UPSTREAM[index]))]
        if key not in UPSTREAM[1-index]: return
        started = time.monotonic()
        an, pr = UPSTREAM[0].pop(key), UPSTREAM[1].pop(key)
        result = {'schema_version':'1.0', 'result_id':new_id(),
                  'anomaly_result_id':an['result_id'], 'prediction_result_id':pr['result_id'],
                  'source_measurement_event_id':key, 'source_cell':an.get('cell_id'),
                  'candidate_destination_cell':None, 'control_execution_status':'UNSUPPORTED',
                  'input_fresh':True, 'processed_at':now(),
                  'source_component_id':'xapp:traffic-steering:001', 'source_runtime_id':RUNTIME}
        result.update(steering(an, pr))
        result['processing_duration_ms'] = round((time.monotonic()-started)*1000, 3)
        OUTPUTS.append(result)
        LAST_OUTPUT = time.monotonic()
        METRICS.update(processed_count=METRICS['processed_count']+1, output_count=METRICS['output_count']+1,
                       last_output_at=now(), last_processing_ms=result['processing_duration_ms'],
                       functional_state='ACTIVE' if result['valid'] else 'INSUFFICIENT_DATA')


def poll():
    while True:
        for i, url in enumerate(URLS):
            try:
                with urllib.request.urlopen(url, timeout=2) as response: payload = json.load(response)
                with LOCK: DEPENDENCIES[i] = True
                events = payload['events']
            except Exception as exc:
                with LOCK:
                    DEPENDENCIES[i] = False
                    METRICS['dependency_error_count'] += 1
                    METRICS['last_error'] = str(exc)
                continue
            for event in events:
                try:
                    if ROLE == 'traffic-steering': process_steering(i, event)
                    else: process_measurement(event)
                except Exception as exc:
                    with LOCK:
                        METRICS['processing_error_count'] += 1
                        METRICS['last_error'] = str(exc)
        time.sleep(1)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        with LOCK:
            age = time.monotonic()-LAST_INPUT if LAST_INPUT else None
            output_age = time.monotonic()-LAST_OUTPUT if LAST_OUTPUT else None
            state = dict(METRICS)
            state.update(component_id=f'xapp:{ROLE}:001', runtime_id=RUNTIME, hostname=socket.gethostname(),
                         input_age=age, output_age=output_age, dependency_available=list(DEPENDENCIES), queue_size=len(OUTPUTS), queue_capacity=OUTPUTS.maxlen)
            if not all(DEPENDENCIES): state['functional_state'] = 'DEPENDENCY_UNAVAILABLE'
            elif age is None or age > FRESH: state['functional_state'] = 'STALE_INPUT'
            elif output_age is None or output_age > FRESH: state['functional_state'] = 'INSUFFICIENT_DATA'
            state['ready'] = state['functional_state'] == 'ACTIVE'
            data = {'events':list(OUTPUTS), 'runtime_id':RUNTIME} if self.path == '/events' else state
            status = 503 if self.path == '/readyz' and not state['ready'] else 200
        if self.path not in ('/events','/status','/healthz','/readyz'):
            self.send_error(404); return
        encoded=json.dumps(data, allow_nan=False).encode()
        self.send_response(status); self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(encoded))); self.end_headers()
        try: self.wfile.write(encoded)
        except (BrokenPipeError, ConnectionResetError): pass
    def log_message(self, *args): pass

if __name__ == '__main__':
    threading.Thread(target=poll, daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
