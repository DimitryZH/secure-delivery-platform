"""Offline Stage failure/attempt guards; never creates a release or cloud client."""
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('stage_rollback', ROOT / 'deploy/online-shop/stage-rollback.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def baseline():
    return [{'kind': 'Deployment', 'metadata': {'name': 'frontend', 'namespace': 'stage'}, 'spec': {
        'replicas': 1, 'strategy': {'type': 'RollingUpdate', 'rollingUpdate': {'maxSurge': 1, 'maxUnavailable': 0}},
        'template': {'spec': {'containers': [{'image': 'registry/frontend@sha256:' + 'a' * 64,
            'readinessProbe': {'httpGet': {'path': '/_healthz', 'port': 8080}},
            'startupProbe': {'httpGet': {'path': '/_healthz', 'port': 8080}}, 'env': [], 'resources': {}}]}}}},
        *[{'kind': 'ConfigMap', 'metadata': {'name': str(i), 'namespace': 'stage'}, 'data': {'fixed': 'value'}} for i in range(38)]]


RELEASE = guard.PIPELINE + '/releases/trail-supply-157-47e32630'


def rollout(identifier):
    name = RELEASE + '/rollouts/' + identifier
    return {'name': name, 'targetId': 'stage', 'state': 'SUCCEEDED', 'approvalState': 'APPROVED', 'phases': [{
        'id': 'stable', 'state': 'SUCCEEDED', 'deploymentJobs': {'deployJob': {'id': 'deploy', 'state': 'SUCCEEDED',
        'jobRun': name.replace('projects/sdp-gcp/', 'projects/738317279206/') + '/jobRuns/job-1'}}}]}


class FailureDelta(unittest.TestCase):
    def test_only_two_reviewed_fields_change_without_mutating_baseline(self):
        original = baseline(); saved = copy.deepcopy(original)
        proposed = guard.failed_update_documents(original)
        self.assertEqual(original, saved)
        self.assertFalse(guard.validate_failed_update(original, proposed)['execution_authorized'])
        proposed[0]['spec'].pop('progressDeadlineSeconds')
        proposed[0]['spec']['template']['spec']['containers'][0]['readinessProbe']['httpGet']['port'] = 8080
        self.assertEqual(proposed, original)

    def test_unrelated_images_security_resources_probes_and_data_cannot_change(self):
        for field in ['image', 'env', 'resources', 'startupProbe', 'data', 'strategy', 'namespace', 'extra']:
            original = baseline(); proposed = guard.failed_update_documents(original); container = proposed[0]['spec']['template']['spec']['containers'][0]
            if field in ['image', 'env', 'resources', 'startupProbe']:container[field] = 'unreviewed'
            elif field == 'data':proposed[1]['data']['fixed'] = 'changed'
            elif field == 'strategy':proposed[0]['spec']['strategy']['rollingUpdate']['maxUnavailable'] = 1
            elif field == 'namespace':proposed[1]['metadata']['namespace'] = 'prod'
            else:proposed.append({'kind': 'Job'})
            with self.subTest(field=field), self.assertRaises(ValueError):guard.validate_failed_update(original, proposed)

    def test_baseline_must_be_complete_immutable_stage_with_zero_unavailable(self):
        for field in ['count', 'namespace', 'strategy', 'image', 'probe', 'deadline']:
            docs = baseline()
            if field == 'count':docs.pop()
            elif field == 'namespace':docs[1]['metadata']['namespace'] = 'dev'
            elif field == 'strategy':docs[0]['spec']['strategy']['rollingUpdate']['maxUnavailable'] = 1
            elif field == 'image':docs[0]['spec']['template']['spec']['containers'][0]['image'] = 'registry/frontend:latest'
            elif field == 'probe':docs[0]['spec']['template']['spec']['containers'][0]['readinessProbe']['httpGet']['port'] = 1234
            else:docs[0]['spec']['progressDeadlineSeconds'] = 1
            with self.subTest(field=field), self.assertRaises(ValueError):guard.failed_update_documents(docs)


class ExplicitAttempt(unittest.TestCase):
    def test_explicit_recovery_selected_among_multiple_historical_successes(self):
        rows = [rollout('stage-001'), rollout('stage-162-rollback-001')]
        self.assertEqual(guard.select_successful_rollout(rows, RELEASE, 'stage-162-rollback-001')['name'], rows[1]['name'])

    def test_historical_success_cannot_mask_failed_or_unapproved_recovery(self):
        for field, value in [('state', 'FAILED'), ('approvalState', 'NEEDS_APPROVAL'), ('targetId', 'prod')]:
            current = rollout('stage-162-rollback-001');current[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):guard.select_successful_rollout([rollout('stage-001'), current], RELEASE, 'stage-162-rollback-001')

    def test_missing_duplicate_and_wrong_release_attempts_are_rejected(self):
        row = rollout('stage-162-rollback-001')
        for rows in [[], [row, row], [rollout('stage-001')]]:
            with self.assertRaises(ValueError):guard.select_successful_rollout(rows, RELEASE, 'stage-162-rollback-001')
        with self.assertRaises(ValueError):guard.select_successful_rollout([row], RELEASE.replace('complete-shop', 'catalog-dev'), 'stage-162-rollback-001')

    def test_job_and_phase_must_belong_to_exact_successful_attempt(self):
        for field in ['phase', 'job_state', 'job_id', 'job_run']:
            row = rollout('stage-162-rollback-001');phase = row['phases'][0];job = phase['deploymentJobs']['deployJob']
            if field == 'phase':phase['state'] = 'FAILED'
            elif field == 'job_state':job['state'] = 'FAILED'
            elif field == 'job_id':job['id'] = 'verify'
            else:job['jobRun'] = rollout('stage-001')['phases'][0]['deploymentJobs']['deployJob']['jobRun']
            with self.subTest(field=field), self.assertRaises(ValueError):guard.select_successful_rollout([row], RELEASE, 'stage-162-rollback-001')

    def test_native_rollback_link_is_required_not_a_description_or_label(self):
        recovery = rollout('stage-162-rollback-001');failed = {'name': guard.PIPELINE + '/releases/trail-supply-162-stage-readiness-failure/rollouts/stage-162-fail-001', 'targetId': 'stage', 'state': 'FAILED', 'approvalState': 'APPROVED', 'rolledBackByRollouts': [recovery['name']]};recovery['rollbackOfRollout'] = failed['name']
        self.assertFalse(guard.validate_recovery_link(failed, recovery)['execution_authorized'])
        for field in ['link', 'backlink', 'failure', 'target', 'approval', 'scope']:
            a, b = copy.deepcopy(failed), copy.deepcopy(recovery)
            if field == 'link':b['rollbackOfRollout'] = ''
            elif field == 'backlink':a['rolledBackByRollouts'] = []
            elif field == 'failure':a['state'] = 'CANCELLED'
            elif field == 'target':b['targetId'] = 'prod'
            elif field == 'approval':a['approvalState'] = 'NEEDS_APPROVAL'
            else:a['name'] = a['name'].replace('complete-shop', 'catalog-dev')
            with self.subTest(field=field), self.assertRaises(ValueError):guard.validate_recovery_link(a, b)


if __name__ == '__main__':
    unittest.main()
