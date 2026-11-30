"""Recorded artifact acceptance consistency; no runtime/cloud claims from fixtures."""
import copy
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('catalog_acceptance_workflow', ROOT / 'deploy/online-shop/workflow.py')
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)
r = w.r


class UpdatedAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.evidence = r.read(ROOT / 'cloudbuild/online-shop/updated-catalog-acceptance.json')
        self.accepted = w.accepted_catalog()

    def test_actual_candidate_reconstruction_and_protected_signing_request(self):
        e, a = self.evidence, self.accepted
        self.assertEqual(a, e['accepted_release'])
        self.assertEqual(e['source']['revision'], r.REVISION)
        candidate = r.candidate(r.policy(), a['configuration_revision'], e['plan'], a['build_id'],
                                a['manifest_digest'], e['config_digest'])
        self.assertEqual(candidate['release_set_id'], a['release_set_id'])
        w.candidate_policy(candidate, e['plan'])
        r.validate_candidate(candidate, r.policy(), a['configuration_revision'], e['plan'])
        self.assertTrue(e['candidate_protection']['temporaryHold'])
        self.assertEqual(e['candidate_protection']['generation'], a['candidate_generation'])
        self.assertEqual(e['candidate_protection']['sha256'], a['candidate_transport_sha256'])
        request = r.signing_request(r.policy(), a['configuration_revision'], e['candidate_protection']['uri'], a['candidate_transport_sha256'])
        self.assertEqual(request['serviceAccount'], r.policy()['signer'])
        self.assertEqual(e['signature_validation'], 'VERIFIED')

    def test_historical_or_mixed_catalog_identity_rejected(self):
        e, a = self.evidence, self.accepted
        original = r.candidate(r.policy(), a['configuration_revision'], e['plan'], a['build_id'], a['manifest_digest'], e['config_digest'])
        previous = r.read(ROOT / 'deploy/online-shop/policy.json')['accepted_release']
        for field in ('build_id', 'manifest_digest', 'release_set_id'):
            candidate = copy.deepcopy(original)
            if field == 'build_id': candidate['build']['id'] = previous[field]
            elif field == 'manifest_digest': candidate['components'][0]['digest'] = previous[field]
            else: candidate['release_set_id'] = previous[field]
            if field != 'release_set_id':
                candidate['release_set_id'] = r.fingerprint({k:v for k,v in candidate.items() if k != 'release_set_id'})
            with self.subTest(field=field), self.assertRaises(ValueError):
                w.candidate_policy(candidate, e['plan'])

    def test_acceptance_cannot_change_producing_configuration(self):
        e, a = self.evidence, self.accepted
        candidate = r.candidate(r.policy(), a['configuration_revision'], e['plan'], a['build_id'], a['manifest_digest'], e['config_digest'])
        with self.assertRaises(ValueError):
            r.validate_candidate(candidate, r.policy(), 'f' * 40, e['plan'])
        pending = w.policy()
        pending['accepted_release'] = None
        with patch.object(w, 'policy', return_value=pending), self.assertRaisesRegex(ValueError, 'accepted_catalog_pending'):
            w.accepted_catalog()


if __name__ == '__main__':
    unittest.main()
