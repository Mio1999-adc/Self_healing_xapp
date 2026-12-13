"""Durable serialized operation records; no orchestration actions live here."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ACTIVE = ('QUEUED', 'VALIDATING', 'EXECUTING', 'VERIFYING')
FINAL = ('SUCCEEDED', 'FAILED', 'BLOCKED', 'TIMED_OUT', 'CANCELLED')
TRANSITIONS = {
    'QUEUED': {'VALIDATING', 'BLOCKED', 'CANCELLED', 'FAILED'},
    'VALIDATING': {'EXECUTING', 'BLOCKED', 'CANCELLED', 'FAILED', 'TIMED_OUT'},
    'EXECUTING': {'VERIFYING', 'FAILED', 'TIMED_OUT'},
    'VERIFYING': {'SUCCEEDED', 'FAILED', 'TIMED_OUT'},
}


def now():
    return datetime.now(timezone.utc).isoformat()


class ConflictError(RuntimeError):
    pass


class OperationStore:
    def __init__(self, path):
        self.path = str(Path(path))
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS operations (
                id TEXT PRIMARY KEY, type TEXT NOT NULL, component TEXT NOT NULL,
                source TEXT NOT NULL, parameters TEXT NOT NULL, state TEXT NOT NULL,
                created_at TEXT NOT NULL, started_at TEXT, completed_at TEXT,
                previous_identity TEXT, new_identity TEXT, infrastructure TEXT,
                functional TEXT, safety TEXT, error TEXT, evidence TEXT)''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            yield db
        finally:
            db.close()

    def create(self, operation_type, component, source, parameters):
        if not all(isinstance(v, str) and v for v in (operation_type, component, source)) or not isinstance(parameters, dict):
            raise ValueError('Expected operation type, component, source and parameter object')
        ident = str(uuid.uuid4())
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            ambiguous = db.execute("""SELECT id FROM operations WHERE state='FAILED' AND
                (error='Backend restarted; outcome requires manual reconciliation' OR
                 error LIKE 'Outcome may be ambiguous; inspect Docker.%') LIMIT 1""").fetchone()
            if ambiguous:
                db.rollback()
                raise ConflictError('An earlier operation has an unreconciled outcome; inspect it before further mutations')
            active = db.execute('SELECT id FROM operations WHERE state IN (?,?,?,?) LIMIT 1', ACTIVE).fetchone()
            if active:
                db.rollback()
                raise ConflictError('Another management operation is active')
            db.execute('INSERT INTO operations(id,type,component,source,parameters,state,created_at) VALUES(?,?,?,?,?,?,?)',
                       (ident, operation_type, component, source, json.dumps(parameters), 'QUEUED', now()))
            db.commit()
        return self.get(ident)

    def get(self, ident):
        with self.connect() as db:
            row = db.execute('SELECT * FROM operations WHERE id=?', (ident,)).fetchone()
        return self._decode(row) if row else None

    def list(self, limit=50, offset=0):
        if not 1 <= limit <= 200 or offset < 0:
            raise ValueError('Invalid pagination')
        with self.connect() as db:
            rows = db.execute('SELECT * FROM operations ORDER BY created_at DESC LIMIT ? OFFSET ?', (limit, offset)).fetchall()
        return [self._decode(row) for row in rows]

    @staticmethod
    def _decode(row):
        record = dict(row)
        for key in ('parameters', 'infrastructure', 'functional', 'safety', 'evidence'):
            if record[key] is not None:
                record[key] = json.loads(record[key])
        return record

    def transition(self, ident, state, *, infrastructure=None, functional=None,
                   safety=None, error=None, previous_identity=None, new_identity=None, evidence=None):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT state FROM operations WHERE id=?', (ident,)).fetchone()
            if not row:
                db.rollback(); raise KeyError(ident)
            if state not in TRANSITIONS.get(row['state'], set()):
                db.rollback(); raise ValueError('Invalid operation state transition')
            started = now() if state == 'EXECUTING' else None
            completed = now() if state in FINAL else None
            db.execute('''UPDATE operations SET state=?, started_at=COALESCE(?,started_at),
                completed_at=COALESCE(?,completed_at), infrastructure=COALESCE(?,infrastructure),
                functional=COALESCE(?,functional), safety=COALESCE(?,safety), error=COALESCE(?,error),
                previous_identity=COALESCE(?,previous_identity),new_identity=COALESCE(?,new_identity),
                evidence=COALESCE(?,evidence) WHERE id=?''',
                (state, started, completed, *(json.dumps(v) if v is not None else None for v in
                 (infrastructure,functional,safety)), error, previous_identity, new_identity,
                 json.dumps(evidence) if evidence is not None else None, ident))
            db.commit()
        return self.get(ident)

    def mark_interrupted_after_restart(self):
        """Fail closed; callers must inspect Docker rather than repeat mutations."""
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            count = db.execute('''UPDATE operations SET state='FAILED',completed_at=?,
                error='Backend restarted; outcome requires manual reconciliation' WHERE state IN (?,?,?,?)''',
                (now(), *ACTIVE)).rowcount
            db.commit()
        return count

    def retain_latest(self, count=1000):
        """Remove older terminal records only; never discard an active operation."""
        if not 1 <= count <= 100000:
            raise ValueError('Invalid retention count')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            removed = db.execute('''DELETE FROM operations WHERE id IN (
                SELECT id FROM operations WHERE state IN (?,?,?,?,?)
                ORDER BY completed_at DESC, id DESC LIMIT -1 OFFSET ?)''', (*FINAL, count)).rowcount
            db.commit()
        return removed
