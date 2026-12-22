import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import status


class StatusTests(unittest.TestCase):
    @patch('status.time.time', return_value=1800000000)
    @patch('status.request_json')
    def test_sample_age(self, request, clock):
        server = {'online': False}
        request.return_value = {'server': server}
        for stamp in [None, 1799999700000, 1800000100, 'bad']:
            server['lastChecked'] = stamp
            with self.assertRaises(ValueError):
                status.query_api(status.SERVER)
        server['lastChecked'] = 1800000000000
        self.assertFalse(status.query_api(status.SERVER)['online'])

    @patch('status.query_websocket', side_effect=TimeoutError)
    @patch('status.query_api')
    def test_fallback(self, api, socket):
        for code, calls in [(404, 2), (429, 1)]:
            api.reset_mock()
            api.side_effect = [HTTPError('', code, '', {}, None), {'online': True}]
            self.assertIs(status.get_status()['online'], True if calls == 2 else None)
            self.assertEqual(api.call_count, calls)

    @patch('status.query_websocket', side_effect=TimeoutError)
    @patch('status.query_api')
    def test_stale_listing_fallback(self, api, socket):
        api.side_effect = [ValueError('Outdated status'), {'online': False}]
        self.assertIs(status.get_status()['online'], False)
        self.assertEqual([call.args[0] for call in api.call_args_list],
                         [status.SERVER, status.JOIN_ADDRESS])
        api.side_effect = [ValueError('Invalid status'), ValueError('Outdated status')]
        self.assertIsNone(status.get_status()['online'])

    @patch.dict(os.environ, GITHUB_EVENT_NAME='schedule')
    @patch.multiple(status, WEBHOOK='test', MESSAGE_ID='')
    @patch('status.request_json')
    def test_no_duplicate_posts(self, request):
        with self.assertRaises(SystemExit):
            status.main()
        request.assert_not_called()

    def test_counts(self):
        for invalid in (True, -1, 1.7, None):
            self.assertIsNone(status.number(invalid))
        self.assertEqual(status.number('0'), 0)
