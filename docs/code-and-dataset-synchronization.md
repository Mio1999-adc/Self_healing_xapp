# Source and dataset synchronization

The desktop is the source-development environment. The server only runs the offline pipeline; it does not deploy the RIC, Docker, SCTP or the gNB. No remote or server access is assumed.

## Code repository

The top-level repository excludes runtime state, generated data and independent upstream clones. See `upstream-dependencies.md` for revisions, the locally preserved srsRAN patch, and third-party license notices. Review all code, copied dependencies, license terms, site-specific addresses and secrets before publishing. Use a private GitHub repository explicitly authorized by its owner. Configure its URL as Git `origin` and push only after review; check the current remote and authorization before pushing. Do not put tokens in URLs or notebooks. The server notebook `notebooks/repository_setup.ipynb` can clone a configured HTTPS GitHub repository without embedded credentials, inspect changes, perform a fast-forward-only update, and check out an exact commit. Private authentication must be set up by the server user with an approved credential mechanism. Checkout and update refuse a dirty working tree.

The versioned profiles in `configs/profiles/` are starting configurations with relative paths; choose dataset and output locations appropriate to each environment. `requirements-offline.txt` does not install PyTorch or CUDA. The independent portable ZIP remains an offline fallback, not the normal code-update method.

## Dataset inventory and synchronization

The verified local source is RCAEval RE2-OB, pinned revision `8b6c06a7a15bcecdbf70b611a13b789c5925dc17`. `data_pipeline.synchronization.inventory.rcaeval_inventory` checks every selected file against the existing upstream-verification record and generates per-file SHA-256 values. The local or already-mounted-filesystem backend (`data_pipeline.synchronization.local`) compares inventories, refuses conflicting files, verifies complete files, resumes only partial files whose existing bytes match, installs completed files without overwrite, and can append a local synchronization history. It does not delete files. Disk space is checked; monitor memory and I/O pressure before and during large runs. A shared filesystem must already be mounted at both ends: availability is not established here.

The desktop can create an inventory using Python (adjust paths and monitor system resources):

```python
from pathlib import Path
import json
from data_pipeline.synchronization.inventory import rcaeval_inventory
root = Path('datasets/raw/rcaeval/8b6c06a7a15bcecdbf70b611a13b789c5925dc17')
case_manifests = Path('results/dataset-acquisition/rcaeval-re2-ob')
cases = sorted(p.stem for p in case_manifests.glob('re2ob_*.json'))
inventory = rcaeval_inventory(root, case_manifests, cases)
Path('rcaeval-inventory.json').write_text(json.dumps(inventory, indent=2))
print('Cases:', len(cases), 'files:', len(inventory['files']), 'inventory:', inventory['inventory_sha256'])
```

Transport the inventory through an approved channel. With an accessible mounted source, use `notebooks/dataset_sync.ipynb`: set the repository, source, destination and inventory paths; run the dry run; review conflicts; only then enable transfer. The manifest hash detects accidental modification and is not a signature; verify its origin separately. For no shared storage, use the previously verified archive transfer in `research_portable/README.md`. S3, rclone, SSH and SFTP transports are not implemented or known to be available.

`accepted_episode_inventory` accepts only manifests explicitly marked `FINALIZED` and `ACCEPTED` with matching file sizes and SHA-256 hashes. No actual RIC-Fault episodes currently exist; no acceptance is inferred from a session or directory name. Graph releases, checkpoints and results can be inventoried with the generic `seal` API only after their own acceptance and provenance checks; no checkpoint compatibility is claimed.

Do not modify a frozen release when more episodes arrive. Create a new source inventory and release while preserving held-out groups. Graph preparation and the telemetry manager remain incomplete; do not use the preview as a train-ready release or initiate formal training.

## Periodic dataset rsync

The user-level `dataset-sync.timer` runs `scripts/schedule-dataset-sync.py` about every six hours and after boot. It uses noninteractive SSH to the configured server and runs dataset rsync at reduced CPU and I/O priority, limited to 2 MiB/s. Only inventory-listed data is sent. The current task is the verified RCAEval inventory at `results/portable-research/rcaeval-inventory.json`; if a finalized, accepted RIC-Fault inventory is later created at `datasets/ric-fault/accepted-inventory.json`, it is also eligible. Merely collecting or writing an episode does not create or accept that inventory.

Before transfer the scheduler requires at least 3 GiB desktop available memory, at least 5 GiB desktop free disk, low memory and I/O pressure, a sustained 65-second safety check, and enough server home space to retain the larger of 5% or 20 GiB after allowing for the full dataset. During transfer it checks desktop pressure and swap activity, checks server disk periodically, stops after one hour, and prevents overlapping runs. Rsync does not delete or overwrite existing destination files. After transfer the scheduler checks all destination SHA-256 digests against the transferred inventory. These limits reduce resource risk; they cannot guarantee future workloads will never cause pressure.

Check progress with `systemctl --user list-timers --all dataset-sync.timer`, `systemctl --user status dataset-sync.service`, and `cat .runtime/dataset-sync/status.json`. Stop recurring runs with `systemctl --user disable --now dataset-sync.timer`. The user service runs without an interactive login because lingering was enabled for this desktop account.
