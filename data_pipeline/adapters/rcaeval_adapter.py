"""Stream selected RCAEval metrics while retaining raw provenance and labels."""
import math
from pathlib import Path

from data_pipeline.dataset_downloader import CASE, REVISION


class RCAEvalAdapter:
    def __init__(self, root, revision=REVISION, batch_size=128):
        if not isinstance(batch_size, int) or isinstance(batch_size, bool) or not 1 <= batch_size <= 2048:
            raise ValueError('batch_size must be from 1 to 2048')
        self.root = Path(root)
        self.revision = revision
        self.batch_size = batch_size

    def cases(self):
        import pyarrow.parquet as pq
        f = pq.ParquetFile(self.root / 'cases.parquet')
        local = {p.name for p in self.root.iterdir() if p.is_dir() and CASE.fullmatch(p.name)}
        for batch in f.iter_batches(batch_size=self.batch_size):
            for row in batch.to_pylist():
                required=['metrics.parquet','inject_time.txt']
                if row.get('has_logs'): required.append('logs.parquet')
                if row.get('has_traces'): required.append('traces.parquet')
                if row['case'] in local and all((self.root / row['case'] / name).is_file() for name in required):
                    yield row

    def metadata(self, case):
        if not CASE.fullmatch(case): raise ValueError('Invalid case name')
        rows = [row for row in self.cases() if row['case'] == case]
        if len(rows) != 1: raise ValueError('Case absent or ambiguous in official metadata')
        return rows[0]

    def metrics(self, case):
        import pyarrow.parquet as pq
        metadata = self.metadata(case)
        path = self.root / case / 'metrics.parquet'
        pf = pq.ParquetFile(path)
        if 'time' not in pf.schema_arrow.names: raise ValueError('Missing time column')
        for batch in pf.iter_batches(batch_size=self.batch_size):
            for row in batch.to_pylist():
                source_time = row['time']
                for metric, value in row.items():
                    if metric == 'time': continue
                    valid = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                    yield {'schema_version':'1.0', 'dataset_id':'RCAEval', 'dataset_revision':self.revision,
                           'source_domain':'microservices', 'case_id':case,
                           'original_record':f'{case}/metrics.parquet', 'source_timestamp':source_time,
                           'timestamp_unit':'seconds_since_unix_epoch', 'metric_name':metric,
                           'metric_value':value if valid else None, 'unit':None,
                           'missing_reason':None if valid else 'null_or_nonfinite',
                           'original_fault':metadata['fault'], 'root_cause_service':metadata['root_cause_service'],
                           'fault_onset':metadata['inject_time'], 'runtime_identity':None,
                           'component_type':'microservice', 'mapping_note':'Raw metric names and units retained; component mapping not inferred.'}

    def traces(self, case):
        import pyarrow.parquet as pq
        self.metadata(case)
        pf = pq.ParquetFile(self.root / case / 'traces.parquet')
        for batch in pf.iter_batches(batch_size=self.batch_size):
            for row in batch.to_pylist():
                yield {'dataset_id':'RCAEval', 'case_id':case, 'original_record':f'{case}/traces.parquet',
                       'trace':row, 'note':'Raw span; no communication edge inferred without parent-span correlation.'}

    def logs(self, case):
        """Yield source log rows unchanged, in bounded Parquet batches."""
        import pyarrow.parquet as pq
        metadata=self.metadata(case)
        if not metadata.get('has_logs'):raise ValueError('Source has no logs for this case')
        for batch in pq.ParquetFile(self.root / case / 'logs.parquet').iter_batches(batch_size=self.batch_size):
            for row in batch.to_pylist():
                yield {'dataset_id':'RCAEval','case_id':case,'original_record':f'{case}/logs.parquet','log':row}

    def annotations(self, case):
        """Case-level annotations, separate from predictive observations."""
        meta=self.metadata(case)
        return {'case_id':case,'original_fault':meta.get('fault'),'root_cause_service':meta.get('root_cause_service'),
                'fault_onset':meta.get('inject_time'),'node_anomaly_supervised':False,
                'pre_fault_normal_supervised':False,'source':'official case metadata'}

    def predictive_metrics(self,case):
        """Remove case annotations from model-eligible raw observations."""
        for record in self.metrics(case):
            yield {k:v for k,v in record.items() if k not in ('original_fault','root_cause_service','fault_onset')}
