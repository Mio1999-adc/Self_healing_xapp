"""Export individually verified RCAEval cases in bounded, independently checked shards."""
import hashlib
import json
from pathlib import Path
from .transfer import export


def _verify(path, item):
    size = item['size_bytes']
    if not path.is_file() or path.stat().st_size != size: raise ValueError('Missing or wrong size: ' + str(path))
    algorithm = item['integrity_algorithm']
    if algorithm == 'sha256': h = hashlib.sha256()
    elif algorithm == 'git_blob_sha1':
        h = hashlib.sha1(); h.update(f'blob {size}\0'.encode())
    else: raise ValueError('Unknown source checksum algorithm')
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''): h.update(block)
    if h.hexdigest() != item['official_digest']: raise ValueError('Source checksum mismatch: ' + str(path))


def export_cases(root, manifest_dir, case_ids, output_dir, max_shard_bytes=250*1024**2):
    root, manifest_dir, output_dir = Path(root), Path(manifest_dir), Path(output_dir)
    if not case_ids or len(set(case_ids)) != len(case_ids): raise ValueError('Select unique case identities')
    if max_shard_bytes <= 0: raise ValueError('Invalid shard size')
    from data_pipeline.dataset_downloader import CASE, REVISION
    from .acquisition import INDEX_SHA256, INDEX_SIZE
    _verify(root/'cases.parquet', {'size_bytes':INDEX_SIZE, 'integrity_algorithm':'sha256', 'official_digest':INDEX_SHA256})
    groups=[]; names=[]; size=0
    for case in sorted(case_ids):
        if not CASE.fullmatch(case): raise ValueError('Invalid case identity')
        manifest=json.loads((manifest_dir/(case+'.json')).read_text())
        if manifest.get('case') != case or manifest.get('revision') != REVISION: raise ValueError('Case manifest mismatch')
        files=manifest.get('files',[])
        if not files or len({x['source_path'] for x in files}) != len(files): raise ValueError('Invalid case manifest files')
        paths=[]; total=0
        for item in files:
            path=item['source_path']
            if not path.startswith(case+'/') or '/' in path[len(case)+1:]: raise ValueError('Invalid source path')
            _verify(root/path,item); paths.append(path); total+=item['size_bytes']
        if not {case+'/'+x for x in ('metrics.parquet','traces.parquet','logs.parquet','inject_time.txt')} <= set(paths):
            raise ValueError('Case manifest lacks required RE2-OB files: '+case)
        if total > max_shard_bytes: raise ValueError('Case exceeds shard size: '+case)
        if names and size+total>max_shard_bytes: groups.append(names); names=[]; size=0
        names.extend(paths); size+=total
    if names: groups.append(names)
    output_dir.mkdir(parents=True,exist_ok=True)
    return [export(root, ['cases.parquet', *group], output_dir/f'rcaeval-cases-{n:03d}.zip', 'rcaeval-verified-cases', source_revision=REVISION)
            for n,group in enumerate(groups,1)]
