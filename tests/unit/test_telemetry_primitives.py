import math
import sys
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'platform/backend'))
from telemetry.counters import counter_rate, cpu_percent
from telemetry.data_quality import align_observations, quality_summary, validate_observation
from telemetry.topology import build_topology, runtime_changes


class CounterTests(unittest.TestCase):
    def test_rate_and_runtime_change(self):
        self.assertEqual(counter_rate(10, 20, 1, 3, 'a', 'a')['rate'], 5)
        self.assertEqual(counter_rate(10, 20, 1, 3, 'a', 'b')['reason'], 'runtime_changed')
        self.assertEqual(counter_rate(10, 1, 1, 3, 'a', 'a')['reason'], 'counter_reset')
        self.assertEqual(counter_rate(None, 1, 1, 3, 'a', 'a')['reason'], 'missing_or_invalid')
        self.assertEqual(counter_rate(1, 2, 1, 1, 'a', 'a')['reason'], 'invalid_interval')
    def test_cpu_percent(self):
        self.assertEqual(cpu_percent(10,20,100,200,4,'a','a'),40)
        self.assertIsNone(cpu_percent(10,1,100,200,4,'a','a'))
        self.assertIsNone(cpu_percent(10,20,100,200,4,'a','b'))
        self.assertIsNone(cpu_percent(None,20,100,200,4,'a','a'))


class TopologyTests(unittest.TestCase):
    def test_provenance_and_placement(self):
        items=[{'logical_id':'x','container_id':'abc','swarm_task_id':'t1','node_id':'node'}]
        configured=[{'source':'x','target':'y','relation':'measurement','direction':'provider_to_consumer','evidence_source':'config'}]
        graph=build_topology(items,configured,'host','node')
        self.assertEqual(len(graph['edges']),3)
        self.assertIsNone(graph['edges'][-1]['observed_communication'])
        self.assertEqual(graph['edges'][1]['evidence'],'matching_swarm_node_id')
        self.assertEqual(len(build_topology(items,configured,'host','other')['edges']),2)
    def test_replacement_keeps_logical_identity(self):
        a=[{'logical_id':'x','swarm_task_id':'old','container_id':'one','desired_replicas':1}]
        b=[{'logical_id':'x','swarm_task_id':'new','container_id':'two','desired_replicas':1}]
        changes=runtime_changes(a,b)
        self.assertEqual({e['change'] for e in changes},{'swarm_task_id','container_id'})
        self.assertTrue(all(e['initiator']=='unattributed' for e in changes))
        with self.assertRaises(ValueError): runtime_changes(a,a+a)


class DataQualityTests(unittest.TestCase):
    def test_missing_invalid_and_units(self):
        catalog={'cpu':{'unit':'percent'}}
        sample={'metric':'cpu','component_id':'x','runtime_id':'task','timestamp':'2026-12-11T00:00:00Z','unit':'percent','value':None}
        self.assertIn('missing_reason_required', validate_observation(sample,catalog,{'x'}))
        sample['missing_reason']='unsupported'
        self.assertEqual(validate_observation(sample,catalog,{'x'}),[])
        sample['value']=math.nan
        self.assertIn('invalid_numeric_value',validate_observation(sample,catalog,{'x'}))
    def test_alignment_does_not_impute(self):
        start=datetime(2026,12,11,tzinfo=timezone.utc)
        records=[{'timestamp':'2026-12-11T00:00:00Z'}, {'timestamp':'2026-12-11T00:00:02Z'}, {'timestamp':'2026-12-11T00:00:01Z'}]
        result=align_observations(records,start,start+timedelta(seconds=2))
        self.assertEqual(len(result['records']),1)
        self.assertEqual(result['rejected'][0]['reason'],'out_of_order')
    def test_quality_records_duplicates_and_missing_without_imputation(self):
        item={'metric':'cpu','component_id':'x','runtime_id':'task','timestamp':'2026-12-11T00:00:00Z','unit':'percent','value':None,'missing_reason':'unavailable'}
        result=quality_summary([item,item],{'cpu':{'unit':'percent'}},{'x'},expected_samples=3)
        self.assertEqual(result['duplicate_records'],1)
        self.assertEqual(result['records_with_missing_values'],2)
        self.assertEqual(result['unobserved_samples'],2)
        with self.assertRaises(ValueError): quality_summary([],{},set(),expected_samples=-1)
