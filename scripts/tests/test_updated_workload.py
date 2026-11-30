"""Updated source and frozen previous-toolchain tests; no cloud evidence is invented."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


p = load('previous_release_test', ROOT / 'cloudbuild/online-shop/previous-release.py')
c = load('updated_complete_test', ROOT / 'cloudbuild/online-shop/complete.py')
a = load('updated_catalog_test', ROOT / 'deploy/online-shop/acceptance.py')


class PreviousToolchainTests(unittest.TestCase):
    def test_snapshot_is_exact_git_content_and_old_contracts_still_plan(self):
        source = p.r.Source(ROOT, p.SNAPSHOT)
        with tempfile.TemporaryDirectory() as directory:
            target = p.materialize_snapshot(source, Path(directory) / 'old')
            for name, digest in p.manifest()['files'].items():
                self.assertEqual(p.r.sha((target / name).read_bytes()), digest)
            previous = load('previous_complete', target / 'cloudbuild/online-shop/complete.py')
            self.assertEqual(previous.r.REVISION, '67b6cd85ae01c698bbf86904d953d5145b7b5820')
            self.assertEqual(previous.profile()['source']['workload_path'], 'workloads/online-shop')
            self.assertEqual(previous.legacy.accepted_catalog(), p.r.read(ROOT / 'deploy/online-shop/policy.json')['accepted_release'])
            if os.environ.get('SDP_AML_REPOSITORY'):
                plans = previous.plans(previous.r.Source(os.environ['SDP_AML_REPOSITORY'], previous.r.REVISION))
                self.assertEqual(len(plans), 10)
                self.assertTrue(all(x['components'][0]['buildArguments']['SOURCE_REVISION'] == previous.r.REVISION for x in plans.values()))

    def test_changed_snapshot_bytes_modes_revision_or_binding_fail_closed(self):
        for defect in ('bytes', 'mode', 'revision', 'binding'):
            source = p.r.Source(ROOT, p.SNAPSHOT)
            blob, git = source.blob, source.git
            if defect == 'bytes':
                source.blob = lambda name: blob(name) + b'\n'
            elif defect == 'mode':
                source.git = lambda *args: b'120000 blob unsafe' if args[0] == 'ls-tree' else git(*args)
            elif defect == 'revision':
                source.revision = 'f' * 40
            with tempfile.TemporaryDirectory() as directory:
                gate = patch.object(p, 'ROOT', Path(directory)) if defect == 'binding' else patch.object(p, 'ROOT', ROOT)
                with gate, self.subTest(defect=defect), self.assertRaises((ValueError, OSError)):
                    p.materialize_snapshot(source, Path(directory) / 'old')

    def test_no_caller_selected_contract_program_or_signing_action(self):
        for action in ('submit', 'attest', 'submit-signing', 'materialize', '../foreign.py', 'rollback'):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, 'action_not_allowed'):
                p.command_line(action, ROOT, ROOT / 'candidate.json')
        command = p.command_line('verify', ROOT, ROOT / 'candidate.json')
        self.assertEqual(command[:3], [sys.executable, '-I', '-B'])
        self.assertEqual(command[-2:], ['--configuration-revision', p.PRODUCER])
        self.assertNotIn('--aml-repo', command)
        journey = p.command_line('endpoint-journey', ROOT, ROOT / 'candidate.json',
                                 frontend='https://shop.runtimeplatforms.dev')
        self.assertIn('--validator-revision', journey)
        self.assertIn(p.SNAPSHOT, journey)
        self.assertEqual(journey[-2:], ['--frontend', 'https://shop.runtimeplatforms.dev'])
        with self.assertRaisesRegex(ValueError, 'invalid_deployment_revision'):
            p.command_line('prepare', ROOT, ROOT / 'candidate.json', deployment='main')

    def test_unknown_or_recomputed_candidate_rejected_before_review_or_execution(self):
        record = {'version': 2, 'configuration_revision': p.PRODUCER, 'components': []}
        record['release_set_id'] = p.r.fingerprint(record)
        for change in ({}, {'release_set_id': p.RELEASE}, {'version': True}, {'configuration_revision': c.r.REVISION}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                p.candidate_bytes(p.r.canonical({**record, **change}))
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / 'candidate.json'
            candidate.write_bytes(p.r.canonical(record))
            with patch.object(sys, 'argv', ['previous-release.py', 'verify', '--candidate', str(candidate), '--review-revision', 'a' * 40]), \
                 patch.object(p.r, 'reviewed_configuration') as review, patch.object(p.subprocess, 'run') as execution:
                self.assertEqual(p.main(), 3)
                review.assert_not_called()
                execution.assert_not_called()

    def test_manifest_cannot_select_unreviewed_snapshot_or_add_executable(self):
        for change in ({'snapshot_revision': 'a' * 40}, {'files': {'unreviewed.py': 'a' * 64}}):
            value = {**p.manifest(), **change}
            with tempfile.TemporaryDirectory() as directory:
                manifest = Path(directory) / 'manifest.json'
                manifest.write_bytes(p.r.canonical(value))
                with patch.object(p, 'MANIFEST', manifest), self.assertRaisesRegex(ValueError, 'unreviewed_previous_release_manifest'):
                    p.manifest()

    @unittest.skipUnless(os.environ.get('SDP_PREVIOUS_CANDIDATE'), 'optional retained private candidate replay')
    def test_recorded_candidate_remains_valid_with_original_plans_and_current_guards_reject_it(self):
        raw = Path(os.environ['SDP_PREVIOUS_CANDIDATE']).read_bytes()
        record = p.candidate_bytes(raw)
        self.assertEqual(record['release_set_id'], p.RELEASE)
        before = copy.deepcopy(record)
        with tempfile.TemporaryDirectory() as directory:
            snapshot = p.materialize_snapshot(p.r.Source(ROOT, p.SNAPSHOT), Path(directory) / 'old')
            previous = load('retained_complete', snapshot / 'cloudbuild/online-shop/complete.py')
            source = previous.r.Source(os.environ['SDP_AML_REPOSITORY'], previous.r.REVISION)
            plans = previous.plans(source)
            refs = previous.references(source, plans)
            previous.validate_candidate(record, p.PRODUCER, refs)
            with self.assertRaises(ValueError):
                c.validate_candidate(record, p.PRODUCER, refs)
            old_deploy = load('retained_deployment', snapshot / 'deploy/online-shop/complete.py')
            documents = old_deploy.render(record, p.SNAPSHOT, refs)
            self.assertEqual(len(documents), 45)
            old_deploy.inventory(documents, record, p.SNAPSHOT, refs)
            # Preserve the original trust checks, including mismatch rejection.
            with patch.object(old_deploy.c, 'reviewed'), patch.object(old_deploy.c.r, 'fetched') as fetched:
                context = fetched.return_value.__enter__.return_value
                context.blob.return_value = b'unreviewed'
                with self.assertRaises(ValueError):
                    old_deploy.reviewed(record, p.SNAPSHOT)
        self.assertEqual(record, before)


class CatalogSourceTests(unittest.TestCase):
    def setUp(self):
        self.expected = c.r.read(ROOT / 'deploy/online-shop/catalog-expectations-v1.json')
        self.record = {'source': {'repository': c.r.AML, 'revision': c.r.REVISION}}

    def test_all_nine_source_products_and_protobuf_int64_units(self):
        value = {'products': copy.deepcopy(self.expected['products'])}
        self.assertEqual(a.catalog(value, self.record)['products'], 9)
        for item in value['products']:
            item['priceUsd']['units'] = str(item['priceUsd']['units'])
            item['priceUsd'].pop('nanos')
        self.assertEqual(a.catalog(value, self.record)['catalog'], 'passed')

    def test_previous_names_prices_missing_duplicate_or_boolean_price_rejected(self):
        for defect in ('name', 'price', 'missing', 'duplicate', 'boolean', 'revision'):
            value = {'products': copy.deepcopy(self.expected['products'])}
            record = copy.deepcopy(self.record)
            if defect == 'name': value['products'][0]['name'] = 'Sunglasses'
            if defect == 'price': value['products'][0]['priceUsd']['units'] = 19
            if defect == 'missing': value['products'].pop()
            if defect == 'duplicate': value['products'][1] = copy.deepcopy(value['products'][0])
            if defect == 'boolean': value['products'][0]['priceUsd']['units'] = True
            if defect == 'revision': record['source']['revision'] = '67b6cd85ae01c698bbf86904d953d5145b7b5820'
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                a.catalog(value, record)

    @unittest.skipUnless(os.environ.get('SDP_AML_REPOSITORY'), 'requires immutable local AML objects')
    def test_expectations_and_planner_hashes_come_from_selected_git_objects(self):
        self.assertEqual(c.r.WORKLOAD, 'workloads/trail-supply')
        source = c.r.Source(os.environ['SDP_AML_REPOSITORY'], c.r.REVISION)
        with self.assertRaisesRegex(ValueError, 'wrong_aml_revision'):
            c.r.Source(os.environ['SDP_AML_REPOSITORY'], '67b6cd85ae01c698bbf86904d953d5145b7b5820').plan()
        raw = source.blob(c.r.WORKLOAD + '/src/productcatalogservice/products.json')
        self.assertEqual('sha256:' + c.r.sha(raw), self.expected['source_sha256'])
        self.assertEqual(c.r.decode(raw)['products'], self.expected['products'])
        source.plan()
        original = source.blob
        source.blob = lambda path: b'raise Exception("must not execute")' if path.endswith('/build_plan.py') else original(path)
        with self.assertRaisesRegex(ValueError, 'aml_contract_hash_mismatch'):
            source.plan()


if __name__ == '__main__':
    unittest.main()
