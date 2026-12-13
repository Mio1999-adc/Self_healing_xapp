import unittest
from datetime import datetime, timezone
from orchestration.e2_consistency import evaluate


class E2ConsistencyTests(unittest.TestCase):
    def setUp(self):self.now=datetime(2026,12,12,14,0,5,tzinfo=timezone.utc)
    def test_indications_do_not_override_disconnected_control_plane(self):
        c={'last_indication_at':'2026-12-12T14:00:04Z','subscription_state':'disconnected'}
        self.assertEqual(evaluate('DISCONNECTED',False,[],c,now=self.now)['state'],'INCONSISTENT')
    def test_connected_requires_all_observations(self):
        c={'last_indication_at':'2026-12-12T14:00:04Z','subscription_state':'active'}
        self.assertEqual(evaluate('CONNECTED',True,[{}],c,now=self.now)['state'],'CONSISTENT_OBSERVED')
        self.assertEqual(evaluate('CONNECTED',True,None,c,now=self.now)['state'],'UNVERIFIED')
    def test_future_and_stale_timestamps_are_not_fresh(self):
        for t in ('2026-12-12T14:00:06Z','2026-12-12T13:50:00Z','invalid'):
            self.assertFalse(evaluate('DISCONNECTED',False,[],{'last_indication_at':t},now=self.now)['observations']['fresh_indication'])
