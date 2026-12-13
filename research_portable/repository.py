"""Explicit, non-destructive Git operations for notebook users."""
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit


def _git(*args,cwd=None):
    env={**os.environ,'GIT_TERMINAL_PROMPT':'0'}
    result=subprocess.run(['git',*args],cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
    if result.returncode: raise RuntimeError('Git operation failed: '+result.stderr.strip())
    return result.stdout.strip()


def _url(url,github_only=True):
    if not isinstance(url,str) or not url: raise ValueError('Repository URL required')
    if github_only:
        if url.startswith('git@github.com:') and not any(c in url for c in (' ','\n','\r')): return url
        parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.hostname!='github.com' or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('Use a GitHub HTTPS URL without credentials or an SSH GitHub URL')
    return url


def clone(url,directory,branch=None,github_only=True):
    url=_url(url,github_only); target=Path(directory)
    if target.exists(): raise FileExistsError('Clone destination already exists')
    cmd=['clone']
    if branch: cmd.extend(['--branch',branch])
    _git(*cmd,'--',url,str(target)); return status(target)


def status(directory):
    path=Path(directory); dirty=_git('status','--porcelain=v1','--untracked-files=normal',cwd=path)
    return {'commit':_git('rev-parse','HEAD',cwd=path),'branch':_git('branch','--show-current',cwd=path),
            'changes':dirty.splitlines(),'clean':not bool(dirty),'origin':_git('remote','get-url','origin',cwd=path)}


def update(directory):
    before=status(directory)
    if not before['clean']: raise RuntimeError('Repository has local changes; update refused')
    if not before['branch']: raise RuntimeError('Detached checkout; select a branch explicitly before updating')
    _git('pull','--ff-only',cwd=directory);return status(directory)


def checkout(directory,revision):
    before=status(directory)
    if not before['clean']: raise RuntimeError('Repository has local changes; checkout refused')
    if not revision or revision.startswith('-') or any(c.isspace() for c in revision): raise ValueError('Invalid revision')
    _git('rev-parse','--verify',revision+'^{commit}',cwd=directory)
    _git('checkout','--detach',revision,'--',cwd=directory);return status(directory)
