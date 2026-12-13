"""Read explicitly accepted RIC-Fault raw files without assuming their schema."""
import json
from pathlib import Path
from data_pipeline.synchronization.inventory import accepted_episode_inventory, safe_file


def accepted_records(root, manifest, source_version, relative_path, max_line_bytes=1024*1024):
    """Verify the complete episode inventory, then stream one declared JSONL file."""
    if not isinstance(max_line_bytes,int) or not 1<=max_line_bytes<=16*1024**2:raise ValueError('Invalid line size bound')
    inventory=accepted_episode_inventory(root,[manifest],source_version)
    items={item['path']:item for item in inventory['files']}
    if relative_path not in items or not relative_path.endswith('.jsonl'):raise ValueError('File is not an accepted JSONL observation')
    path=safe_file(root,relative_path)
    with path.open('rb') as handle:
        while True:
            line=handle.readline(max_line_bytes+1)
            if not line:break
            if len(line)>max_line_bytes:raise ValueError('Observation exceeds line limit')
            row=json.loads(line)
            if not isinstance(row,dict):raise ValueError('Observation must be an object')
            yield {'episode_id':items[relative_path]['source_id'],'source_path':relative_path,'raw_observation':row}
