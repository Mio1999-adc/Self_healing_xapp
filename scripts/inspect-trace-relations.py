#!/usr/bin/env python3
"""Inspect actual parent/child span relationships with bounded memory.

This produces case-level diagnostics, not time-causal model features or proof
that a span link is a network message.
"""
import argparse
import json
import os
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]
REVISION='8b6c06a7a15bcecdbf70b611a13b789c5925dc17'
p=argparse.ArgumentParser();p.add_argument('case',choices=['re2ob_checkoutservice_cpu_1','re2ob_checkoutservice_delay_1']);args=p.parse_args()
file=ROOT/'datasets/raw/rcaeval'/REVISION/args.case/'traces.parquet'
fd,path=tempfile.mkstemp(prefix='trace-relation-',suffix='.sqlite',dir=ROOT/'.runtime');os.close(fd)
try:
    db=sqlite3.connect(path);db.execute('PRAGMA temp_store=FILE');db.execute('PRAGMA cache_size=-4096')
    db.execute('CREATE TABLE span(trace TEXT NOT NULL, span TEXT NOT NULL, parent TEXT, service TEXT NOT NULL, PRIMARY KEY(trace,span)) WITHOUT ROWID')
    parquet=pq.ParquetFile(file); seen=inserted=invalid=0
    for batch in parquet.iter_batches(batch_size=2048,columns=['traceID','spanID','parentSpanID','serviceName']):
        rows=[]
        for row in batch.to_pylist():
            seen+=1;t,s,par,svc=(row['traceID'],row['spanID'],row['parentSpanID'],row['serviceName'])
            if not all(isinstance(v,str) and v for v in (t,s,svc)):
                invalid+=1;continue
            rows.append((t,s,par if isinstance(par,str) else None,svc))
        before=db.total_changes;db.executemany('INSERT OR IGNORE INTO span VALUES(?,?,?,?)',rows)
        inserted+=db.total_changes-before
    db.commit()
    matched=db.execute('SELECT COUNT(*) FROM span c JOIN span p ON p.trace=c.trace AND p.span=c.parent').fetchone()[0]
    cross=db.execute('''SELECT p.service,c.service,COUNT(*) FROM span c JOIN span p
        ON p.trace=c.trace AND p.span=c.parent WHERE p.service != c.service
        GROUP BY p.service,c.service ORDER BY COUNT(*) DESC''').fetchall()
    report={'case':args.case,'source':str(file.relative_to(ROOT)),'span_rows':seen,
            'valid_unique_trace_span_ids':inserted,'invalid_ids':invalid,
            'duplicate_trace_span_ids':seen-invalid-inserted,'matched_parent_links':matched,
            'cross_service_parent_links':sum(row[2] for row in cross),
            'relations':[{'parent_service':a,'child_service':b,'count':n} for a,b,n in cross],
            'interpretation':'Parent-child span association; does not by itself prove network direction, causality or measured latency. Case-wide counts are not causal graph features.'}
    out=ROOT/'results/dataset-acquisition/continuation-20261212'/(args.case+'-trace-relations.json')
    out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='relations'}))
finally:
    if 'db' in locals(): db.close()
    for suffix in ('','-journal','-wal','-shm'):
        try:os.unlink(path+suffix)
        except FileNotFoundError:pass
