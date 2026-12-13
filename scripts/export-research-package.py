#!/usr/bin/env python3
"""Export an allowlisted, offline research package without raw datasets or secrets."""
import argparse
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from research_portable.transfer import export
p = argparse.ArgumentParser(); p.add_argument('archive'); args = p.parse_args()
roots = ['research_portable','data_pipeline']
paths=[]
for dirname in roots:
    paths.extend(str(p.relative_to(ROOT)) for p in (ROOT / dirname).rglob('*') if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts and p.suffix in ('.py','.ipynb','.md','.txt'))
result=export(ROOT, paths, args.archive, 'ric-research-portable', source_revision='workspace-unversioned', dependencies=['Python >=3.9','pyarrow for parquet','Jupyter kernel; torch and torch-geometric optional'])
print('Archive:',result['archive']); print('SHA-256:',result['sha256']); print('Files:',len(result['manifest']['files']))
