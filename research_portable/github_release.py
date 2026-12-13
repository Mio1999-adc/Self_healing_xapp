"""GitHub release asset retrieval with resumable, checksum-verified files."""
import json
import os
from pathlib import Path
import re
import shutil
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from data_pipeline.synchronization.inventory import sha256


class _SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new and urlparse(newurl).hostname != urlparse(req.full_url).hostname:
            new.remove_header('Authorization')
        return new


def _open(url, token=None, headers=None):
    if urlparse(url).scheme != 'https' or urlparse(url).hostname != 'api.github.com':
        raise ValueError('Only GitHub API endpoints are permitted')
    h = {'User-Agent':'research-dataset-client', 'X-GitHub-Api-Version':'2022-11-28', **(headers or {})}
    if token: h['Authorization'] = 'Bearer ' + token
    return build_opener(_SafeRedirect()).open(Request(url,headers=h), timeout=60)


def release(repo, tag, token=None):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo): raise ValueError('Invalid repository')
    url='https://api.github.com/repos/'+repo+'/releases/tags/'+quote(tag,safe='')
    with _open(url,token,{'Accept':'application/vnd.github+json'}) as response:
        value=json.load(response)
    return {x['name']: {'url': x['url'], 'size':x['size']} for x in value['assets']}


def download(asset, destination, expected_size, expected_sha256, *, token=None, reserve_bytes=0, retries=3):
    """Download via the authenticated asset API. The token is never written to disk."""
    dest=Path(destination); dest.parent.mkdir(parents=True,exist_ok=True)
    if expected_size < 0 or reserve_bytes < 0 or not re.fullmatch('[0-9a-f]{64}',expected_sha256): raise ValueError('Invalid expected size or checksum')
    if dest.exists():
        if dest.is_file() and dest.stat().st_size==expected_size and sha256(dest)==expected_sha256: return dest
        raise FileExistsError('Existing destination differs')
    part=dest.with_name(dest.name+'.partial')
    if part.is_symlink(): raise ValueError('Partial path is a symlink')
    for attempt in range(retries):
        offset=part.stat().st_size if part.exists() else 0
        if offset > expected_size: raise ValueError('Partial file exceeds expected size')
        if shutil.disk_usage(dest.parent).free < expected_size-offset+reserve_bytes: raise OSError('Insufficient disk space including reserve')
        try:
            if offset < expected_size:
                headers={'Accept':'application/octet-stream'}
                if offset: headers['Range']=f'bytes={offset}-'
                with _open(asset['url'],token,headers) as response:
                    if offset and response.status != 206:
                        offset=0
                    if offset and not response.headers.get('Content-Range','').startswith(f'bytes {offset}-'):
                        raise ValueError('Incorrect Content-Range')
                    with part.open('ab' if offset else 'wb') as out:
                        while True:
                            block=response.read(1024*1024)
                            if not block: break
                            out.write(block)
                            if out.tell()>expected_size: raise ValueError('Download exceeds expected size')
            if part.stat().st_size != expected_size or sha256(part)!=expected_sha256: raise ValueError('Download checksum or size mismatch')
            os.link(part,dest); part.unlink()
            return dest
        except (HTTPError,URLError,TimeoutError,ConnectionError):
            if attempt+1==retries: raise
            time.sleep(min(2**attempt,8))
    raise RuntimeError('Download failed')
