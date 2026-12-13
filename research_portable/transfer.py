"""Streaming, integrity checked portable ZIP exchange; uses only the standard library."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
import zipfile
from datetime import datetime, timezone

SCHEMA = 'research-transfer-v1'
MANIFEST = 'transfer-manifest.json'
MAX_BYTES = 20 * 1024 ** 3


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def safe_name(name):
    p = PurePosixPath(name)
    if not name or '\\' in name or p.is_absolute() or any(x in ('', '.', '..') for x in name.split('/')):
        raise ValueError('Unsafe archive path: ' + name)
    return str(p)


def export(root, names, archive, package_id, version='1.0', source_revision='unversioned', dependencies=None):
    root, archive = Path(root).resolve(), Path(archive)
    inventory = []
    for name in sorted(set(names)):
        name = safe_name(name)
        p = root / name
        if p.is_symlink() or not p.is_file() or root not in p.resolve().parents:
            raise ValueError('Missing, symlinked or outside source file: ' + name)
        if name == MANIFEST:
            raise ValueError('Reserved manifest name')
        inventory.append({'path': name, 'size': p.stat().st_size, 'sha256': digest(p)})
    if not inventory:
        raise ValueError('Cannot export an empty package')
    manifest = {'schema_version': SCHEMA, 'package_id': package_id, 'package_version': version,
                'created_at': datetime.now(timezone.utc).isoformat(), 'source_revision': source_revision,
                'dependencies': dependencies or [], 'files': inventory}
    archive.parent.mkdir(parents=True, exist_ok=True)
    if archive.exists():
        raise FileExistsError(archive)
    fd, tmp = tempfile.mkstemp(prefix='.export-', dir=archive.parent); os.close(fd)
    try:
        with zipfile.ZipFile(tmp, 'w', compression=zipfile.ZIP_DEFLATED, allowZip64=True) as z:
            z.writestr(MANIFEST, json.dumps(manifest, indent=2) + '\n')
            for item in inventory:
                z.write(root / item['path'], item['path'])
        os.replace(tmp, archive)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return {'archive': str(archive), 'sha256': digest(archive), 'manifest': manifest}


def import_archive(archive, destination, expected_sha256=None, max_bytes=MAX_BYTES):
    archive, destination = Path(archive), Path(destination)
    actual_hash = digest(archive)
    if expected_sha256 and actual_hash != expected_sha256.lower():
        raise ValueError('Archive checksum mismatch')
    destination.mkdir(parents=True, exist_ok=True)
    destination = destination.resolve()
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        names = [safe_name(i.filename) for i in infos]
        if len(set(names)) != len(names) or names.count(MANIFEST) != 1:
            raise ValueError('Duplicate or missing archive entries')
        if any(i.is_dir() or stat.S_ISLNK(i.external_attr >> 16) for i in infos):
            raise ValueError('Directories and symbolic links are not supported')
        if sum(i.file_size for i in infos) > max_bytes:
            raise ValueError('Archive exceeds extraction limit')
        if z.getinfo(MANIFEST).file_size > 8 * 1024 * 1024:
            raise ValueError('Manifest too large')
        m = json.loads(z.read(MANIFEST))
        if m.get('schema_version') != SCHEMA or not isinstance(m.get('files'), list):
            raise ValueError('Unsupported manifest')
        entries = {safe_name(x['path']): x for x in m['files']}
        if len(entries) != len(m['files']) or set(names) != set(entries) | {MANIFEST}:
            raise ValueError('Unexpected or duplicate file entries')
        for name, entry in entries.items():
            info = z.getinfo(name)
            if info.file_size != entry['size']:
                raise ValueError('Archive member size mismatch: ' + name)
        if shutil.disk_usage(destination).free < sum(e['size'] for e in entries.values()) + 64 * 1024**2:
            raise ValueError('Insufficient disk space for extraction')
        with tempfile.TemporaryDirectory(prefix='.import-', dir=destination) as td:
            stage = Path(td)
            for name, entry in entries.items():
                target = stage / name; target.parent.mkdir(parents=True, exist_ok=True)
                h = hashlib.sha256(); count = 0
                with z.open(name) as source, target.open('xb') as out:
                    while True:
                        block = source.read(1024 * 1024)
                        if not block: break
                        count += len(block)
                        if count > entry['size']: raise ValueError('Member exceeds declared size')
                        h.update(block); out.write(block)
                if count != entry['size'] or h.hexdigest() != entry['sha256']:
                    raise ValueError('File checksum mismatch: ' + name)
            for name, entry in entries.items():
                target = destination / name
                if any(p.is_symlink() for p in [target, *target.parents] if p != destination.parent):
                    raise ValueError('Destination contains symbolic link')
                if target.exists() and (not target.is_file() or digest(target) != entry['sha256']):
                    raise FileExistsError('Existing file differs: ' + name)
            for name in entries:
                target = destination / name; target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists(): os.replace(stage / name, target)
    return {'archive_sha256': actual_hash, 'verified_files': len(entries), 'manifest': m}
