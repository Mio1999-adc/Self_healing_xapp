# Portable research utilities

This package contains the existing offline public-data preview, a guarded RCAEval downloader, and integrity-checked ZIP utilities. It does not contain a train-ready graph release or a completed telemetry manager. The source workspace is unversioned; the transfer manifest hashes each included file. No Docker or RIC is required.

Use a Python 3.9+ Jupyter kernel. `pyarrow` is needed for Parquet; PyTorch and PyTorch Geometric are optional and are not installed automatically. Execute cells from the extracted package root. The server needs at least 5 GiB free and Linux resource pressure information for the guarded download. Download uses the pinned upstream release; a missing or warning-level resource observation fails closed.

For upload, use the separately provided `transfer_bootstrap.ipynb`: upload it and the package ZIP in JupyterLab, set the archive filename and SHA-256 displayed by the exporter, then run its cells. Open the extracted notebooks and run `environment_check.ipynb` first. On a server without network, export verified case files locally using `research_portable.transfer.export`, upload the archive and import it with `import_archive`; matching files are reused and conflicting files are never overwritten. Transfer individual subsets within your institution only after reviewing the upstream dataset license. Dataset license and code license are listed as MIT by the upstream Hugging Face card and repository; retain attribution and license terms.

Run acquisition with `benchmark_acquisition.ipynb`. Acquisition verifies the pinned index and each fetched file; it downloads sequentially and creates a manifest only after each case completes. The source does not expose partial-file resume in this implementation; it resumes at verified files and cases. The notebooks that mention graph release, labeling and PyG explicitly report missing capabilities rather than fabricating results. Do not train models using the historical preview.

Export output reports using `transfer.export` on an explicit list of files relative to their common directory; download the resulting ZIP through JupyterLab's file browser. `transfer.import_archive` verifies the expected archive checksum when supplied and verifies every file before installing it. Keep the checksum separately from the archive: a manifest inside a ZIP alone does not authenticate its origin.

## Offline dataset transfer

From the **desktop project root**, run this Python code with a project environment that can import `research_portable` (it does not require Docker). Choose cases and an output directory, and keep the printed digests for verification. Existing archives are never overwritten.

```python
from pathlib import Path
from research_portable.dataset_export import export_cases
root = Path('datasets/raw/rcaeval/8b6c06a7a15bcecdbf70b611a13b789c5925dc17')
manifest_dir = Path('results/dataset-acquisition/rcaeval-re2-ob')
cases = sorted(p.stem for p in manifest_dir.glob('re2ob_*.json'))
for result in export_cases(root, manifest_dir, cases, 'results/dataset-transfer', 250 * 1024**2):
    print(result['archive'], result['sha256'])
```

Upload the shards through JupyterLab. After the research package has been extracted, run a notebook cell in its package root for each shard:

```python
from pathlib import Path
from research_portable.transfer import import_archive
from data_pipeline.dataset_downloader import REVISION
archive = Path('uploaded-cases.zip')  # uploaded shard
expected_sha256 = 'PASTE_THE_DESKTOP_SHA256_HERE'
result = import_archive(archive, Path('data') / REVISION, expected_sha256)
print(result['verified_files'], 'files verified')
```

Archive shards include the checksum-verified official index and complete selected case files. `import_archive` verifies both the independently supplied archive checksum and every member. The selected cases were verified against upstream checksums on the desktop before export. Re-importing a shard reuses matching files; mismatching existing files fail without replacement. The notebook inspection checks file presence; retain each original transfer ZIP and manifest as provenance and do not interpret file presence by itself as upstream checksum verification.

A research server can export reports without a terminal:

```python
from research_portable.transfer import export
result = export('reports', ['environment.json', 'inspection.json'],
                'research-results.zip', 'research-results')
print('Download this archive:', result['archive'], 'SHA-256:', result['sha256'])
```

Add only reports that actually exist. Select the ZIP in the JupyterLab file browser to download it and keep the printed checksum separately.
