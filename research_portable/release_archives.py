"""Checksummed, independently extractable raw dataset shards.

Only accepted source inventories are packaged. This module does not publish or
assert scientific training readiness. Archives are never allowed to overwrite.
"""
import gzip
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
from datetime import datetime, timezone

from data_pipeline.synchronization.inventory import relative_name, safe_file, sha256, validate_inventory

ASSET_LIMIT = 2 * 1024**3


def package(root, inventory, output, *, version, source_commit, provenance, license_name,
            cases_per_archive=10, max_archive_bytes=ASSET_LIMIT - 1, compression_level=3):
    validate_inventory(inventory)
    if not version or not source_commit or not provenance or not license_name:
        raise ValueError('Version, source commit, provenance and license are required')
    if cases_per_archive < 1 or not 0 < max_archive_bytes < ASSET_LIMIT or not 0 <= compression_level <= 9:
        raise ValueError('Invalid packaging limits')
    root, output = Path(root), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise FileExistsError('Choose an empty release directory')
    cases = sorted({x['source_id'] for x in inventory['files']} - {'official-index'})
    if not cases: raise ValueError('No accepted cases')
    shared = [x for x in inventory['files'] if x['source_id'] == 'official-index']
    archives = []
    for i in range(0, len(cases), cases_per_archive):
        group = cases[i:i + cases_per_archive]
        files = shared + [x for x in inventory['files'] if x['source_id'] in group]
        name = f'raw-{i // cases_per_archive + 1:03d}.tar.gz'
        final = output / name
        tmp = output / (name + '.partial')
        try:
            with tmp.open('xb') as raw:
                with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=compression_level, mtime=0) as gz:
                    with tarfile.open(fileobj=gz, mode='w|') as tar:
                        for item in files:
                            path = safe_file(root, item['path'])
                            if path.stat().st_size != item['size'] or sha256(path) != item['sha256']:
                                raise ValueError('Source mismatch: ' + item['path'])
                            info = tarfile.TarInfo(item['path']); info.size = item['size']; info.mode = 0o644
                            with path.open('rb') as source: tar.addfile(info, source)
            if tmp.stat().st_size > max_archive_bytes: raise ValueError('Archive exceeds limit; reduce cases per archive')
            os.replace(tmp, final)
            entry = {'name': name, 'size': final.stat().st_size, 'sha256': sha256(final),
                     'extracted_size': sum(x['size'] for x in files), 'cases': group, 'files': files}
            verify_archive(final, entry)
            archives.append(entry)
        finally:
            tmp.unlink(missing_ok=True)
    manifest = {'schema_version': 'raw-dataset-release-v1', 'dataset': inventory['dataset'],
                'dataset_version': version, 'source_revision': inventory['source_version'],
                'source_inventory_sha256': inventory['inventory_sha256'], 'source_commit': source_commit,
                'source_provenance': provenance, 'source_license': license_name,
                'created_at': datetime.now(timezone.utc).isoformat(), 'case_count': len(cases),
                'training_readiness': 'NOT_TRAIN_READY', 'archives': archives}
    (output/'dataset_manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    (output/'SHA256SUMS.txt').write_text(''.join(f"{x['sha256']}  {x['name']}\n" for x in archives))
    (output/'README.md').write_text(f"# {inventory['dataset']} raw dataset\n\nSource: {provenance}\nLicense: {license_name}\n\nVerified raw observations; not an accepted train-ready graph release.\n")
    return manifest


def verify_archive(archive, entry, destination=None, reserve_bytes=0):
    """Verify every member; optionally stage and install files without overwrites."""
    archive = Path(archive)
    if archive.stat().st_size != entry['size'] or sha256(archive) != entry['sha256']:
        raise ValueError('Archive checksum or size mismatch')
    expected = {relative_name(x['path']): x for x in entry['files']}
    if len(expected) != len(entry['files']): raise ValueError('Duplicate manifest member')
    if destination is not None:
        dest = Path(destination); dest.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(dest).free < entry['extracted_size'] + reserve_bytes:
            raise OSError('Insufficient storage including reserve')
        stage_ctx = tempfile.TemporaryDirectory(prefix='.raw-import-', dir=dest)
    else:
        stage_ctx = tempfile.TemporaryDirectory(prefix='raw-verify-')
    with stage_ctx as stage:
        seen = set()
        with tarfile.open(archive, 'r|gz') as tar:
            for member in tar:
                name = relative_name(member.name)
                if not member.isfile() or name not in expected or name in seen:
                    raise ValueError('Unsafe, unexpected or duplicate archive member: ' + name)
                item = expected[name]
                if member.size != item['size']: raise ValueError('Member size mismatch')
                target = Path(stage)/name; target.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as src, target.open('xb') as out:
                    shutil.copyfileobj(src, out, 1024*1024)
                if sha256(target) != item['sha256']: raise ValueError('Member checksum mismatch: ' + name)
                seen.add(name)
        if seen != set(expected): raise ValueError('Missing archive members')
        if destination is not None:
            for name, item in expected.items():
                target = dest/name
                for parent in [target, *target.parents]:
                    if parent == dest.parent: break
                    if parent.is_symlink(): raise ValueError('Symlink in destination')
                if target.exists() and (not target.is_file() or target.stat().st_size != item['size'] or sha256(target) != item['sha256']):
                    raise FileExistsError('Destination conflict: ' + name)
            for name in expected:
                target=dest/name; target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists():
                    try: os.link(Path(stage)/name, target)
                    except FileExistsError: raise FileExistsError('Concurrent destination change: '+name)
    return {'verified_files': len(expected), 'archive': archive.name, 'installed': destination is not None}
