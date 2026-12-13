import unittest
from data_pipeline.partitioning.grouped_split import grouped_split
from data_pipeline.features.normalization import fit_training, transform


class GroupedSplitTests(unittest.TestCase):
    def test_groups_do_not_cross_splits(self):
        data=[{'episode_id':f'e{i}{j}','source_group':f'g{i}'} for i in range(5) for j in range(2)]
        r=grouped_split(data,seed=17)
        self.assertEqual(r,grouped_split(data,seed=17))
        groups=list(map(set,r['groups'].values()))
        self.assertFalse(groups[0]&groups[1] or groups[0]&groups[2] or groups[1]&groups[2])
        self.assertEqual(sum(map(len,r['episodes'].values())),10)
    def test_insufficient_or_duplicate_episodes_rejected(self):
        with self.assertRaises(ValueError):grouped_split([{'episode_id':'a','source_group':'a'},{'episode_id':'b','source_group':'b'}])
        with self.assertRaises(ValueError):grouped_split([{'episode_id':'a','source_group':'a'}]*3)


class TrainingNormalizationTests(unittest.TestCase):
    def test_fit_only_training_and_constant(self):
        rows=[{'episode_id':'train','feature':'cpu','value':4},{'episode_id':'train','feature':'cpu','value':4}]
        stats=fit_training(rows,{'train'})
        self.assertTrue(stats['cpu']['constant']);self.assertEqual(transform(4,'cpu',stats)['value'],0)
        self.assertFalse(transform(None,'cpu',stats)['available'])
        with self.assertRaises(ValueError):fit_training(rows+[{'episode_id':'test','feature':'cpu','value':9}],{'train'})
        with self.assertRaises(ValueError):transform(1,'unknown',stats)
