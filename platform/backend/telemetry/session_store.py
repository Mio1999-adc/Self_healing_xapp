"""Persistent telemetry session journal; no live sampler or API side effects.

The store is a recording primitive, not an acceptance decision. A caller is
responsible for collection, authentication, timing and semantic validation.
"""
import hashlib
import json
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

STATES = {'CREATED', 'RECORDING', 'FINALIZING', 'COMPLETED', 'INTERRUPTED', 'FAILED', 'REJECTED'}


def _now(): return datetime.now(timezone.utc).isoformat()


def _write_atomic(path, value):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf8') as f:
        json.dump(value, f, sort_keys=True, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)


def _hash(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()


class SessionStore:
    """Single-writer, explicitly managed JSONL session with crash reconciliation."""
    def __init__(self, root, minimum_free_bytes=2*1024**3):
        self.root=Path(root); self.root.mkdir(parents=True, exist_ok=True)
        self.minimum_free_bytes=minimum_free_bytes

    def _dir(self, session_id):
        try: valid=str(uuid.UUID(session_id)) == session_id
        except (ValueError, TypeError, AttributeError): valid=False
        if not valid: raise ValueError('Invalid session identity')
        return self.root/session_id

    def _get(self, session_id):
        return json.loads((self._dir(session_id)/'manifest.json').read_text())

    def create(self, interval_seconds):
        if isinstance(interval_seconds,bool) or not isinstance(interval_seconds,(int,float)) or not 1 <= interval_seconds <= 3600:
            raise ValueError('Interval must be between 1 and 3600 seconds')
        sid=str(uuid.uuid4()); path=self._dir(sid); path.mkdir()
        manifest={'schema_version':'telemetry-session-v1','session_id':sid,'state':'CREATED',
                  'created_at':_now(),'interval_seconds':interval_seconds,'record_count':0,
                  'acceptance':'NOT_ASSESSED','limitation':'Semantic and completeness validation required'}
        _write_atomic(path/'manifest.json',manifest)
        return manifest

    def start(self, sid):
        d=self._dir(sid); m=self._get(sid)
        if m['state']!='CREATED': raise ValueError('Session is not in CREATED state')
        if shutil.disk_usage(self.root).free < self.minimum_free_bytes: raise RuntimeError('Insufficient disk space')
        with (d/'observations.jsonl').open('x',encoding='utf8'): pass
        m.update(state='RECORDING',started_at=_now()); _write_atomic(d/'manifest.json',m); return m

    def append(self, sid, observation):
        d=self._dir(sid); m=self._get(sid)
        if m['state']!='RECORDING': raise ValueError('Session is not recording')
        if not isinstance(observation,dict) or not isinstance(observation.get('observed_at'),str):
            raise ValueError('Observation must have an observed_at timestamp')
        if shutil.disk_usage(self.root).free < self.minimum_free_bytes: raise RuntimeError('Insufficient disk space')
        encoded=json.dumps(observation,allow_nan=False,separators=(',',':'))+'\n'
        if len(encoded.encode('utf8')) > 1024*1024: raise ValueError('Observation exceeds size bound')
        with (d/'observations.jsonl').open('a',encoding='utf8') as f: f.write(encoded); f.flush()
        # Counts are finalized from disk, avoiding a misleading per-write commit claim.

    def finalize(self,sid):
        d=self._dir(sid); m=self._get(sid)
        if m['state']!='RECORDING': raise ValueError('Session is not recording')
        m['state']='FINALIZING'; _write_atomic(d/'manifest.json',m)
        try:
            data=d/'observations.jsonl'; count=0
            with data.open(encoding='utf8') as f:
                for line in f:
                    json.loads(line); count+=1
            verification={'file':'observations.jsonl','sha256':_hash(data),'size_bytes':data.stat().st_size,
                          'valid_json_records':count,'semantic_validation':'NOT_RUN'}
            _write_atomic(d/'verification.json',verification)
            m.update(state='COMPLETED',completed_at=_now(),record_count=count,artifact_sha256=verification['sha256'])
            _write_atomic(d/'manifest.json',m); return m
        except Exception as exc:
            m.update(state='FAILED',error=str(exc)); _write_atomic(d/'manifest.json',m); raise

    def reconcile_interrupted(self):
        changed=[]
        for path in self.root.glob('*/manifest.json'):
            try:
                m=json.loads(path.read_text())
                if m.get('state') in ('RECORDING','FINALIZING'):
                    m.update(state='INTERRUPTED',interrupted_at=_now(),acceptance='NOT_ASSESSED')
                    _write_atomic(path,m); changed.append(m['session_id'])
            except (OSError,ValueError,KeyError):
                continue
        return changed
