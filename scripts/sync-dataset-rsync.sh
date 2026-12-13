#!/usr/bin/env bash
# Transfer inventory-listed research data, never source code or unlisted files.
set -euo pipefail
ROOT=$(git -C "$(dirname "${BASH_SOURCE[0]}")/.." rev-parse --show-toplevel)
REVISION='8b6c06a7a15bcecdbf70b611a13b789c5925dc17'
SOURCE="$ROOT/datasets/raw/rcaeval/$REVISION"
INVENTORY="$ROOT/results/portable-research/rcaeval-inventory.json"
if [[ -z ${DATASET_SYNC_HOST:-} && -f "$ROOT/.runtime/dataset-sync.env" ]]; then
  while IFS= read -r line; do
    if [[ $line == DATASET_SYNC_HOST=* ]]; then DATASET_SYNC_HOST=${line#DATASET_SYNC_HOST=}; fi
  done < "$ROOT/.runtime/dataset-sync.env"
fi
DESTINATION="${DATASET_SYNC_HOST:-}:~/Self_healing_xApp/data/raw/rcaeval/$REVISION/"
MODE='dry-run'
usage() {
  cat <<'HELP'
Usage: scripts/sync-dataset-rsync.sh [--apply] [--source DIR]
       [--inventory FILE] [--destination PATH]

Defaults to a dry run of the verified RCAEval RE2 Online Boutique inventory.
Set DATASET_SYNC_HOST in the local .runtime/dataset-sync.env file.
--apply             Verify local source checksums and transfer the dataset.
--source DIR        Dataset root containing the inventory's relative paths.
--inventory FILE    Validated RCAEval or accepted RIC-Fault inventory.
--destination PATH  Dataset-only destination, local or user@host:path/.

Existing destination files are not replaced and no files are deleted. A copy
of the inventory is transferred with the data. Verify the destination against
that inventory afterwards: rsync does not prove that skipped files match.
The script never selects source code or directories outside the inventory.
HELP
}
while (($#)); do
  case "$1" in
    --apply) MODE='apply'; shift ;;
    --source) (($#>=2)) || { usage >&2; exit 2; }; SOURCE=$2; shift 2 ;;
    --inventory) (($#>=2)) || { usage >&2; exit 2; }; INVENTORY=$2; shift 2 ;;
    --destination) (($#>=2)) || { usage >&2; exit 2; }; DESTINATION=$2; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; usage >&2; exit 2 ;;
  esac
done
[[ -n $DESTINATION && $DESTINATION != -* ]] || { echo 'Invalid destination' >&2; exit 2; }
[[ $DESTINATION != :* ]] || { echo 'Configure DATASET_SYNC_HOST or use --destination.' >&2; exit 2; }
command -v rsync >/dev/null || { echo 'rsync is not installed' >&2; exit 1; }
LIST=$(mktemp "${TMPDIR:-/tmp}/ric-dataset-files.XXXXXXXX")
HASHFILE=$(mktemp "${TMPDIR:-/tmp}/ric-dataset-hash.XXXXXXXX")
trap 'rm -f -- "$LIST" "$HASHFILE"' EXIT
PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}" python3 - "$SOURCE" "$INVENTORY" "$LIST" "$HASHFILE" "$MODE" <<'PY'
import json, sys
from pathlib import Path
from data_pipeline.synchronization.inventory import validate_inventory, safe_file, sha256
root, manifest, list_path, hash_path, mode = sys.argv[1:]
root=Path(root); inv=validate_inventory(json.loads(Path(manifest).read_text()))
if inv['dataset'] not in ('RCAEval-RE2-OB','RIC-Fault'):
    raise ValueError('Only RCAEval RE2-OB or accepted RIC-Fault dataset inventories are allowed')
if mode == 'apply':
    from research_portable.resource_safety import observe
    from research_portable.acquisition import safety_check
    safety_check(root)
    _, assessment=observe(65,5,root)
    if assessment['state'] != 'SAFE':
        raise RuntimeError('Resource assessment blocked transfer: '+str(assessment['reasons']))
allowed_suffixes={'.json','.jsonl','.parquet','.csv','.txt','.yaml','.yml'}
with open(list_path,'wb') as output:
    for record in inv['files']:
        name=record['path']
        if Path(name).suffix.lower() not in allowed_suffixes:
            raise ValueError('Non-dataset file type rejected: '+name)
        path=safe_file(root,name)
        if path.stat().st_size != record['size']:
            raise ValueError('Source size mismatch: '+name)
        if mode == 'apply':
            safety_check(root)
            if sha256(path) != record['sha256']:
                raise ValueError('Source checksum mismatch: '+name)
        output.write(name.encode('utf-8')+b'\0')
Path(hash_path).write_text(inv['inventory_sha256'])
print('Dataset:',inv['dataset'],'files:',len(inv['files']),'inventory:',inv['inventory_sha256'],flush=True)
PY
INVENTORY_HASH=$(cat "$HASHFILE")
printf 'Source: %s\nDestination: %s\nMode: %s\n' "$SOURCE/" "$DESTINATION" "$MODE"
args=(--archive --verbose --human-readable --partial --progress --ignore-existing
      --from0 --files-from="$LIST")
if [[ -n ${DATASET_RSYNC_BWLIMIT_KIB:-} ]]; then
  [[ $DATASET_RSYNC_BWLIMIT_KIB =~ ^[0-9]+$ ]] && ((DATASET_RSYNC_BWLIMIT_KIB > 0)) || { echo 'Invalid bandwidth limit' >&2; exit 2; }
  args+=(--bwlimit="$DATASET_RSYNC_BWLIMIT_KIB")
fi
if [[ $MODE == dry-run ]]; then args+=(--dry-run --itemize-changes); fi
rsync "${args[@]}" -- "${SOURCE%/}/" "$DESTINATION"
manifest_args=(--verbose --human-readable --ignore-existing)
if [[ $MODE == dry-run ]]; then manifest_args+=(--dry-run --itemize-changes); fi
rsync "${manifest_args[@]}" -- "$INVENTORY" "${DESTINATION%/}/dataset-inventory-${INVENTORY_HASH}.json"
printf '%s\n' 'Verify all destination files against the transferred inventory before accepting the data.'
