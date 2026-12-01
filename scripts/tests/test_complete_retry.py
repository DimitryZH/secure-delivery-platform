"""Native retry guards; all Cloud Build operations are offline fakes."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from release_fixtures import accepted_policy

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('retry_test', ROOT / 'cloudbuild/online-shop/retry.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
OLD = '11111111-2222-3333-4444-555555555555'
NEW = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
REV = 'c' * 40


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        gate = patch.object(m, 'ROOT', Path(self.directory.name))
        gate.start(); self.addCleanup(gate.stop)
        gate = patch.object(m.c.legacy, 'policy', return_value=accepted_policy(m.c.r))
        gate.start(); self.addCleanup(gate.stop)
        self.plan = {'components': [{'id': 'adservice', 'buildArguments': {'SOURCE_REVISION': m.c.r.REVISION}}]}
        self.request = m.c.build_request('adservice', REV, self.plan)
        self.failed = {**copy.deepcopy(self.request), 'id': OLD, 'status': 'FAILURE', 'createTime': '2026-12-01T00:00:00Z', 'finishTime': '2026-12-01T00:01:00Z'}
        self.new = {**copy.deepcopy(self.request), 'id': NEW, 'status': 'WORKING', 'createTime': '2026-12-01T00:01:00Z'}
        self.cloud = Mock()
        self.cloud.build.side_effect = lambda policy, identity: self.failed if identity == OLD else self.new

    def run_retry(self):
        return m.retry(self.cloud, REV, 'adservice', OLD, self.plan)

    def listed(self, *rows):
        return m.c.r.canonical({'builds': list(rows)})

    def operation(self):
        return m.c.r.canonical({'name': 'operations/retry', 'metadata': {'build': {'id': NEW}}})

    def test_exact_failed_request_native_retry_and_readback(self):
        self.cloud.request.side_effect = [self.listed(self.failed), self.operation(), self.listed(self.failed, self.new)]
        result = self.run_retry()
        self.assertEqual(result['build_id'], NEW)
        writes = [call for call in self.cloud.request.call_args_list if len(call.args) == 2]
        self.assertEqual(len(writes), 1)
        self.assertTrue(writes[0].args[0].endswith('/' + OLD + ':retry'))
        self.assertEqual(writes[0].args[1], {'projectId': m.c.r.policy()['project'], 'id': OLD})

    def test_success_or_active_replacement_is_reused_without_post(self):
        for status in ('SUCCESS', 'WORKING', 'QUEUED'):
            self.cloud.reset_mock()
            self.cloud.request.side_effect = None
            self.cloud.request.return_value = self.listed(self.failed, {**self.new, 'status': status})
            self.assertEqual(self.run_retry()['status'], 'existing_builds')
            self.assertTrue(all(len(call.args) == 1 for call in self.cloud.request.call_args_list))

    def test_lost_post_response_recovers_without_second_post(self):
        self.cloud.request.side_effect = [self.listed(self.failed), OSError('uncertain'), self.listed(self.failed, self.new)]
        self.assertEqual(self.run_retry()['status'], 'recovered_builds')
        self.assertEqual(sum(len(x.args) == 2 for x in self.cloud.request.call_args_list), 1)

    def test_uncertain_no_replacement_leaves_intent_and_blocks_another_post(self):
        self.cloud.request.side_effect = [self.listed(self.failed), OSError('uncertain'), self.listed(self.failed)]
        with self.assertRaisesRegex(ValueError, 'uncertain_do_not_resubmit'):
            self.run_retry()
        self.cloud.request.side_effect = None
        self.cloud.request.return_value = self.listed(self.failed)
        self.cloud.reset_mock()
        with self.assertRaises(FileExistsError):
            self.run_retry()
        self.assertTrue(all(len(x.args) == 1 for x in self.cloud.request.call_args_list))

    def test_mismatched_request_non_failure_stale_target_and_attempt_budget_rejected(self):
        for status in ('SUCCESS', 'WORKING', 'CANCELLED'):
            self.failed['status'] = status
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.run_retry()
        self.failed['status'] = 'FAILURE'
        changed = copy.deepcopy(self.failed)
        changed['source']['gitSource']['revision'] = 'f' * 40
        self.cloud.request.return_value = self.listed(changed)
        with self.assertRaisesRegex(ValueError, 'unexpected_matching_complete_build'):
            self.run_retry()
        newer = {**self.new, 'status': 'FAILURE'}
        self.cloud.request.return_value = self.listed(self.failed, newer)
        with self.assertRaisesRegex(ValueError, 'latest_failure'):
            self.run_retry()
        oldest = {**self.failed, 'id': '00000000-1111-2222-3333-444444444444', 'createTime': '2026-11-01T00:00:00Z'}
        self.cloud.build.side_effect = lambda policy, identity: self.failed if identity == OLD else oldest
        self.cloud.request.return_value = self.listed(self.failed, oldest, {**oldest, 'id': 'bbbbbbbb-1111-2222-3333-444444444444'}, {**oldest, 'id': 'dddddddd-1111-2222-3333-444444444444'})
        with self.assertRaisesRegex(ValueError, 'attempt_budget'):
            self.run_retry()

    def test_cooldown_blocks_post(self):
        self.failed['finishTime'] = m.datetime.now(m.timezone.utc).isoformat()
        self.cloud.request.return_value = self.listed(self.failed)
        with self.assertRaisesRegex(ValueError, 'cooldown'):
            self.run_retry()
        self.assertTrue(all(len(x.args) == 1 for x in self.cloud.request.call_args_list))


if __name__ == '__main__':
    unittest.main()
