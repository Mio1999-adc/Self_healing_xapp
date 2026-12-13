"""Bounded on-disk parent-child span associations with conservative cutoffs.

Completion-time availability is an approximation: source ingestion timestamps
are absent, so actual availability may be later. Parent-to-child denotes span
hierarchy, not proven network direction or failure propagation.
"""
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile


def _sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def build_index(source,target,expected_sha256=None,batch_size=1024,resource_guard=None):
    import pyarrow.parquet as pq
    source,target=Path(source),Path(target)
    if target.exists():raise FileExistsError(target)
    if not 1<=batch_size<=2048:raise ValueError('batch_size outside bounded range')
    if expected_sha256 is None:raise ValueError('Source SHA-256 is required')
    if resource_guard:resource_guard()
    if _sha(source)!=expected_sha256:raise ValueError('Source checksum mismatch')
    target.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(target.parent).free < max(2*1024**3,source.stat().st_size*8):raise RuntimeError('Insufficient disk for bounded trace indexing')
    fd,tmp=tempfile.mkstemp(prefix='.trace-index-',suffix='.sqlite',dir=target.parent);os.close(fd)
    db=None
    try:
        db=sqlite3.connect(tmp);db.execute('PRAGMA temp_store=FILE');db.execute('PRAGMA cache_size=-4096')
        db.execute('CREATE TABLE span(trace TEXT NOT NULL, span TEXT NOT NULL, parent TEXT, service TEXT NOT NULL, start_us INTEGER NOT NULL, end_us INTEGER NOT NULL, status INTEGER, PRIMARY KEY(trace,span)) WITHOUT ROWID')
        cols=['traceID','spanID','parentSpanID','serviceName','startTimeMillis','startTime','duration','statusCode']
        source_rows=invalid=duplicates=missing_status=0
        for batch in pq.ParquetFile(source).iter_batches(batch_size=batch_size,columns=cols):
            if resource_guard:resource_guard()
            rows=[]
            for row in batch.to_pylist():
                source_rows+=1;t,s,svc=row['traceID'],row['spanID'],row['serviceName'];par=row['parentSpanID']
                start,ms,duration,status=(row['startTime'],row['startTimeMillis'],row['duration'],row['statusCode'])
                valid=all(isinstance(v,str) and bool(v) for v in (t,s,svc)) and isinstance(start,int) and isinstance(ms,int) and isinstance(duration,int) and (status is None or isinstance(status,int)) and start>0 and duration>=0 and abs(start//1000-ms)<=1
                if not valid:invalid+=1;continue
                if status is None:missing_status+=1
                rows.append((t,s,par if isinstance(par,str) and par else None,svc,start,start+duration,status))
            before=db.total_changes;db.executemany('INSERT OR IGNORE INTO span VALUES(?,?,?,?,?,?,?)',rows);duplicates+=len(rows)-(db.total_changes-before)
        db.commit()
        if duplicates:raise ValueError(f'Duplicate trace/span identities require independent validation: {duplicates}')
        db.execute('''CREATE TABLE relation AS SELECT p.service AS parent_service,c.service AS child_service,
                   MAX(p.end_us,c.end_us) AS available_us, c.duration AS child_duration_us,c.status AS child_status
                   FROM (SELECT *,end_us-start_us AS duration FROM span) c JOIN span p
                   ON p.trace=c.trace AND p.span=c.parent WHERE p.service != c.service''')
        db.execute('CREATE INDEX relation_available ON relation(available_us)')
        valid_count=db.execute('SELECT COUNT(*) FROM span').fetchone()[0]
        matches=db.execute('SELECT COUNT(*) FROM span c JOIN span p ON p.trace=c.trace AND p.span=c.parent').fetchone()[0]
        parent_references=db.execute('SELECT COUNT(*) FROM span WHERE parent IS NOT NULL').fetchone()[0]
        cross=db.execute('SELECT COUNT(*) FROM relation').fetchone()[0]
        report={'source_sha256':expected_sha256,'source_rows':source_rows,'valid_spans':valid_count,'invalid_spans':invalid,'spans_without_status':missing_status,
                'duplicate_trace_span_ids':duplicates,'matched_parent_links':matches,
                'missing_parent_references':parent_references-matches,'cross_service_links':cross,
                'availability':'max(parent completion, child completion); ingestion timestamp unavailable',
                'direction':'parent-to-child span association; not proven causal or network direction'}
        db.execute('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        import json
        db.executemany('INSERT INTO metadata VALUES(?,?)',[(k,json.dumps(v)) for k,v in report.items()]);db.commit();db.close();db=None
        os.link(tmp,target)
        return report
    finally:
        if db is not None:db.close()
        for suffix in ('','-journal','-wal','-shm'):
            try:os.unlink(tmp+suffix)
            except FileNotFoundError:pass


def relations_between(index,start_us,cutoff_us):
    if not isinstance(start_us,int) or not isinstance(cutoff_us,int) or start_us>=cutoff_us:raise ValueError('Invalid half-open observation interval')
    with sqlite3.connect(f'file:{Path(index).resolve()}?mode=ro',uri=True) as db:
        rows=db.execute('''SELECT parent_service,child_service,COUNT(*),SUM(child_status != 0),COUNT(child_status),AVG(child_duration_us)
                           FROM relation WHERE available_us>=? AND available_us<?
                           GROUP BY parent_service,child_service ORDER BY parent_service,child_service''',(start_us,cutoff_us))
        return [{'source':a,'destination':b,'association_count':n,'completed_error_count':e,'status_observed_count':observed,'mean_child_span_duration_us':lat,
                 'evidence':'completed_parent_child_spans','cutoff_us':cutoff_us} for a,b,n,e,observed,lat in rows]
