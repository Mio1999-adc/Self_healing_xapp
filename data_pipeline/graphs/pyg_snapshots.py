"""Lazy PyG conversion of validated public snapshot artifacts, no RIC dependency."""
from collections import OrderedDict
import json
from pathlib import Path
from .trace_relationships import _sha


class SnapshotStore:
    def __init__(self,graph_file,index_file,cache_size=16):
        if not isinstance(cache_size,int) or not 0<=cache_size<=256:raise ValueError('Invalid cache size')
        self.path=Path(graph_file);self.index=json.loads(Path(index_file).read_text());self.cache_size=cache_size;self.cache=OrderedDict()
        if _sha(self.path)!=self.index.get('snapshot_sha256'):raise ValueError('Snapshot checksum mismatch')
        if len(self.index['offsets'])!=len(self.index['timestamps']):raise ValueError('Invalid index')
        offsets=self.index['offsets'];times=self.index['timestamps']
        if any(not isinstance(x,int) or x<0 for x in offsets) or any(a>=b for a,b in zip(offsets,offsets[1:])) or any(a>=b for a,b in zip(times,times[1:])):raise ValueError('Offsets and timestamps must increase')
    def __len__(self):return len(self.index['offsets'])
    def __getitem__(self,n):
        if not isinstance(n,int) or n<0 or n>=len(self):raise IndexError(n)
        if n in self.cache:
            self.cache.move_to_end(n);return self.cache[n].clone()
        with self.path.open('rb') as f:f.seek(self.index['offsets'][n]);record=json.loads(f.readline())
        if record['timestamp']!=self.index['timestamps'][n] or record['case_id']!=self.index['case_id']:raise ValueError('Snapshot index mismatch')
        from torch_geometric.data import HeteroData
        import torch
        data=HeteroData();nodes=record['nodes'];nodelen=len(nodes)
        feature_count=len(record['features'])
        data['xapp'].x=torch.tensor([x['values'] for x in nodes],dtype=torch.float32).reshape(nodelen,feature_count)
        data['xapp'].feature_mask=torch.tensor([x['available'] for x in nodes],dtype=torch.bool).reshape(nodelen,feature_count)
        data['xapp'].active=torch.tensor([x['active'] for x in nodes],dtype=torch.bool)
        data['xapp'].candidate_mask=torch.tensor([x['candidate'] for x in nodes],dtype=torch.bool)
        data['xapp'].logical_id=[x['id'] for x in nodes]
        edges=record['edges'];key=('xapp','communication','xapp')
        data[key].edge_index=torch.tensor([[e['source'] for e in edges],[e['destination'] for e in edges]],dtype=torch.long).reshape(2,-1)
        data[key].weight=torch.tensor([e['weight'] for e in edges],dtype=torch.float32)
        data[key].weight_mask=torch.tensor([e['weight_available'] for e in edges],dtype=torch.bool)
        data.timestamp=int(record['timestamp']);data.case_id=record['case_id']
        if self.cache_size:
            self.cache[n]=data.clone()
            while len(self.cache)>self.cache_size:self.cache.popitem(last=False)
        return data


def temporal_batch(windows):
    """Batch equal-length sequences without joining nodes across independent graphs."""
    from torch_geometric.data import Batch
    if not windows or not windows[0] or any(len(w)!=len(windows[0]) for w in windows):raise ValueError('Equal nonempty temporal windows required')
    for window in windows:
        if len({d.case_id for d in window})!=1:raise ValueError('Window crosses case boundary')
        times=[d.timestamp for d in window]
        if any(a>=b for a,b in zip(times,times[1:])):raise ValueError('Temporal ordering invalid')
    return [Batch.from_data_list([window[t] for window in windows]) for t in range(len(windows[0]))]
