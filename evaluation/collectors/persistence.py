"""Single-writer, append-only measurement storage with explicit recovery."""
import hashlib
import json
import os
from pathlib import Path
from evaluation.measurement import atomic_summary

SCHEMA = 'collection-record-v1'


def _id(value):
    if not isinstance(value, str) or not value or value in ('.', '..') or '/' in value or '\\' in value:
        raise ValueError('Invalid identifier')
    return value


def validate_record(record):
    if not isinstance(record, dict) or record.get('schema_version') != SCHEMA:
        raise ValueError('Unsupported collection record schema')
    for k in ('record_id', 'record_type', 'experiment_id', 'run_id', 'provenance'):
        _id(record.get(k)) if k != 'provenance' else _nonempty(record.get(k))
    json.dumps(record, allow_nan=False)
    return record


def _nonempty(value):
    if not isinstance(value, str) or not value: raise ValueError('Provenance required')


def stable_id(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class MeasurementStore:
    """One writer per run; duplicates are checked by streaming the existing file.

    An incomplete trailing line prevents append and must be preserved and repaired
    explicitly by the operator. A completed run cannot be reopened for writing.
    """
    def __init__(self, output_dir, experiment_id, run_id, config, resume=False):
        self.experiment_id=_id(experiment_id); self.run_id=_id(run_id)
        self.path=Path(output_dir)/experiment_id/run_id
        self.path.mkdir(parents=True, exist_ok=True)
        self.config={'experiment_id':experiment_id,'run_id':run_id,'schema_version':SCHEMA,'configuration':config}
        metadata=self.path/'experiment_metadata.json'
        if metadata.exists():
            if not resume or json.loads(metadata.read_text()) != self.config: raise ValueError('Existing run or incompatible configuration')
            if (self.path/'measurement_manifest.json').exists(): raise ValueError('Completed run cannot be resumed')
        else: atomic_summary(metadata,self.config)

    def records(self, record_type):
        path=self.path/(_id(record_type)+'.jsonl')
        if not path.exists(): return
        with path.open('rb') as f:
            for line in f:
                if not line.endswith(b'\n'): raise ValueError('Interrupted trailing record; file preserved')
                try: record=json.loads(line)
                except (ValueError,UnicodeDecodeError) as e: raise ValueError('Invalid record; file preserved') from e
                validate_record(record)
                if record['experiment_id']!=self.experiment_id or record['run_id']!=self.run_id or record['record_type']!=record_type: raise ValueError('Record identity mismatch')
                yield record

    def append(self, record):
        if (self.path/'measurement_manifest.json').exists(): raise ValueError('Finalized run cannot be modified')
        validate_record(record)
        if record['experiment_id']!=self.experiment_id or record['run_id']!=self.run_id: raise ValueError('Run identity mismatch')
        kind=record['record_type']
        for old in self.records(kind):
            if old['record_id']==record['record_id']:
                if old != record: raise ValueError('Conflicting duplicate record ID')
                return False
        path=self.path/(kind+'.jsonl')
        data=(json.dumps(record,sort_keys=True,allow_nan=False)+'\n').encode()
        if len(data)>1024*1024: raise ValueError('Record exceeds size limit')
        with path.open('ab') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        return True

    def finalize(self, outcome='complete'):
        if outcome not in ('complete','interrupted','failed'): raise ValueError('Invalid outcome')
        files={}
        for path in sorted(self.path.glob('*.jsonl')):
            n=sum(1 for _ in self.records(path.stem)); h=hashlib.sha256()
            with path.open('rb') as f:
                for block in iter(lambda:f.read(65536), b''):h.update(block)
            files[path.name]={'records':n,'bytes':path.stat().st_size,'sha256':h.hexdigest()}
        result={'schema_version':SCHEMA,'experiment_id':self.experiment_id,'run_id':self.run_id,'outcome':outcome,'files':files}
        atomic_summary(self.path/'measurement_manifest.json',result)
        return result
