import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / 'platform' / 'backend'
if str(BACKEND) not in sys.path:
    sys.path.append(str(BACKEND))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import fastapi  # noqa: F401
    import docker  # noqa: F401
except ImportError:
    api = None
else:
    spec = importlib.util.spec_from_file_location('research_api', BACKEND / 'main.py')
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)


@unittest.skipIf(api is None, 'Management API dependencies are not installed')
class ManagementReadOnlyTests(unittest.TestCase):
    def test_only_scoped_operation_is_exposed(self):
        self.assertEqual(api.capabilities()['mutating_operations'], ['replace recommendation service'])
        mutations = [(route.path, route.methods) for route in api.app.routes
                     if 'POST' in (route.methods or set()) or 'PATCH' in (route.methods or set())]
        self.assertEqual(len(mutations), 1)
        self.assertEqual(mutations[0][0], '/api/v1/operations')

    def test_services_unavailable_fails_closed(self):
        with patch.object(api, 'snapshot', side_effect=RuntimeError('private detail')):
            response = api.services()
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b'private detail', response.body)

    def test_unknown_component_rejected(self):
        with patch.object(api, 'snapshot', return_value=[]):
            with self.assertRaises(api.HTTPException) as raised:
                api.service('unrelated:service')
        self.assertEqual(raised.exception.status_code, 404)

if __name__ == '__main__':
    unittest.main()

@unittest.skipIf(api is None, 'Management API dependencies are not installed')
class ManagementAuthorizationTests(unittest.TestCase):
    def request(self, headers):
        return api.Request({'type':'http','method':'POST','path':'/api/v1/operations',
                            'headers': [(k.encode(),v.encode()) for k,v in headers.items()]})
    def test_token_origin_and_host_checks(self):
        good={'host':'127.0.0.1:8765','origin':'http://127.0.0.1:8765','x-management-token':'secret'}
        with patch.object(api, 'management_token', 'secret'):
            api.authorize(self.request(good))
            for changes, status in [({'x-management-token':'wrong'},401),
                                     ({'origin':'http://evil.example'},403),
                                     ({'host':'evil.example:8765'},403)]:
                with self.subTest(changes=changes), self.assertRaises(api.HTTPException) as raised:
                    api.authorize(self.request({**good,**changes}))
                self.assertEqual(raised.exception.status_code,status)
    def test_extra_operation_parameters_rejected(self):
        with self.assertRaises(ValueError):
            api.OperationRequest(action='replace',target='xapp:traffic-steering:001',command='rm')
