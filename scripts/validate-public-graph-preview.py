#!/usr/bin/env python3
"""Check the current partial public graph and window artifacts."""
import hashlib,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'datasets/graphs/rcaeval-public-preview-v0.1'
index=ROOT/'datasets/graphs/rcaeval-window-preview-v0.1'
manifest=json.loads((source/'manifest.json').read_text());win_manifest=json.loads((index/'manifest.json').read_text())
assert win_manifest['source_manifest_sha256']==hashlib.sha256((source/'manifest.json').read_bytes()).hexdigest()
counts={'snapshots':0,'windows':0,'nodes':0,'edges':0,'masked_values':0}
for case in manifest['cases']:
    graphfile=source/case['output_file']; h=hashlib.sha256()
    with graphfile.open('rb') as f:
        previous=None
        for line in f:
            h.update(line); g=json.loads(line);counts['snapshots']+=1
            assert g['case_id']==case['case_id'] and (previous is None or previous<g['timestamp'])
            previous=g['timestamp'];ids=set()
            assert not g['edges'];counts['edges']+=len(g['edges'])
            for node in g['nodes']:
                assert node['id'] not in ids;ids.add(node['id'])
                assert node['source_type']=='microservice' and len(node['values'])==len(node['available'])==6
                assert all(isinstance(x,(int,float)) and math.isfinite(x) for x in node['values'])
                assert all(isinstance(x,bool) for x in node['available'])
                assert all(value==0 for value,available in zip(node['values'],node['available']) if not available)
                assert 'root_cause' not in node and 'fault' not in node
                counts['nodes']+=1;counts['masked_values']+=sum(not x for x in node['available'])
    assert h.hexdigest()==manifest['files'][graphfile.name]['sha256']
    with (index/(case['case_id']+'-windows.jsonl')).open() as f,graphfile.open('rb') as snapshots:
        for line in f:
            w=json.loads(line);assert w['case_id']==case['case_id'] and w['length']==12
            snapshots.seek(w['start_byte_offset']); points=[json.loads(snapshots.readline()) for _ in range(w['length'])]
            assert all(p['case_id']==w['case_id'] for p in points)
            assert points[0]['timestamp']==w['start_time'] and points[-1]['timestamp']==w['reference_time']
            assert all(b['timestamp']-a['timestamp']==1 for a,b in zip(points,points[1:]))
            counts['windows']+=1
report={'result':'PASS_FOR_PARTIAL_PREVIEW_ONLY','counts':counts,'train_ready':False,
        'limitations':manifest['limitations']+win_manifest['limitations']}
out=ROOT/'results/dataset-acquisition/continuation-20261212/public-graph-validation.json'
out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
