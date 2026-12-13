import unittest
from research_ml.metrics import anomaly_metrics,classification_metrics

class OfflineMetricTests(unittest.TestCase):
 def test_binary_ties_and_missing(self):
  m=anomaly_metrics([{'score':.9,'label':1},{'score':.5,'label':0},{'score':.5,'label':1},{'score':.1,'label':0},{'supervised':False}])
  self.assertEqual(m['excluded'],1);self.assertAlmostEqual(m['roc_auc'],.875)
  self.assertAlmostEqual(m['average_precision'],(1+2/3)/2)
  self.assertIsNone(anomaly_metrics([{'score':.2,'label':1}])['roc_auc'])
 def test_classification(self):
  m=classification_metrics([{'label':'a','prediction':'a'},{'label':'b','prediction':'a'},{'label':'b','prediction':'b'}],['a','b'])
  self.assertEqual(m['confusion_matrix'],[[1,0],[1,1]])
  self.assertAlmostEqual(m['accuracy'],2/3);self.assertAlmostEqual(m['balanced_accuracy'],.75)
