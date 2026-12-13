import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('host_safety', Path(__file__).resolve().parents[2] / 'platform/backend/resources/host_safety.py')
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)


def make_sample(t):
    return {'monotonic': t, 'memory_available_bytes': 5 * host.GIB,
            'swap_in_pages': 10, 'swap_out_pages': 10, 'oom_kills_since_boot': 0, 'page_size': 4096,
            'disk_free_bytes': 20 * host.GIB,
            'pressure': {'memory': {'full': {'avg10': 0}}, 'io': {'full': {'avg10': 0}}}}


class HostSafetyTests(unittest.TestCase):
    def test_window_and_swap_occupancy(self):
        a, b = make_sample(0), make_sample(60)
        a['swap_used_bytes'] = b['swap_used_bytes'] = 4 * host.GIB
        self.assertEqual(host.assess([a, b])['state'], 'SAFE')
        self.assertEqual(host.assess([a, make_sample(59)])['state'], 'UNKNOWN')

    def test_memory_and_io_rules(self):
        a, b = make_sample(0), make_sample(60)
        b['pressure']['memory']['full']['avg10'] = 5
        self.assertEqual(host.assess([a, b])['state'], 'UNSAFE')
        b = make_sample(60)
        b['pressure']['io']['full']['avg10'] = 21
        self.assertEqual(host.assess([a, b])['state'], 'WARNING')
        b['swap_in_pages'] += 16000
        self.assertEqual(host.assess([a, b])['state'], 'UNSAFE')

    def test_any_bad_interval_blocks_even_if_latest_is_safe(self):
        a, b, c = make_sample(0), make_sample(30), make_sample(60)
        b['memory_available_bytes'] = host.GIB
        self.assertEqual(host.assess([a, b, c])['state'], 'UNSAFE')

    def test_counter_reset_is_unknown(self):
        a, b = make_sample(0), make_sample(60)
        b['swap_out_pages'] = 0
        self.assertEqual(host.assess([a, b])['state'], 'UNKNOWN')

    def test_oom_kill_during_window_is_unsafe(self):
        a, b = make_sample(0), make_sample(60)
        b['oom_kills_since_boot'] = 1
        self.assertEqual(host.assess([a, b])['state'], 'UNSAFE')

if __name__ == '__main__':
    unittest.main()
