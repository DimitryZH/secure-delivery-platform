#!/usr/bin/env python3
"""Controlled native retry of a failed canonical complete-component build.

An operational client only: the remote build still executes its original reviewed
Git SHA. Producing/verifying/signing trust files and requests are not modified.
"""
import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location('complete_retry_contract', HERE / 'complete.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


class LookupOnly:
    def __init__(self, cloud):
        self.cloud = cloud

    def request(self, url, body=None):
        c.require(body is None, 'retry_lookup_cannot_create_build')
        return self.cloud.request(url)


def matching(cloud, request):
    # Reuse the canonical matcher, including exact steps/options/identity checks.
    # Its create path is disabled here, including during uncertain recovery.
    result = c.submit_once(LookupOnly(cloud), request)
    return result['builds']


def retry(cloud, revision, component, failed_id, plan):
    request = c.build_request(component, revision, plan)
    original = cloud.build(c.r.policy(), failed_id)
    c.require(original.get('status') in ('FAILURE', 'TIMEOUT', 'INTERNAL_ERROR'),
              'retry_requires_failed_terminal_build')
    found = matching(cloud, request)
    c.require(any(x['id'] == failed_id for x in found), 'failed_build_not_in_canonical_request')
    live = [x for x in found if x['status'] not in ('FAILURE', 'TIMEOUT', 'INTERNAL_ERROR', 'CANCELLED')]
    if live:
        c.require(len(live) == 1, 'ambiguous_existing_replacement')
        return {'status': 'existing_builds', 'builds': live, 'resubmitted': False}
    observed = [cloud.build(c.r.policy(), x['id']) for x in found]
    newest = max(observed, key=lambda x: (x.get('createTime', ''), x['id']))
    c.require(newest['id'] == failed_id, 'retry_must_select_latest_failure')
    c.require(len(found) < 4, 'component_attempt_budget_exhausted')
    finished = datetime.fromisoformat(newest['finishTime'].replace('Z', '+00:00'))
    c.require(finished.tzinfo is not None and
              (datetime.now(timezone.utc) - finished).total_seconds() >= 900,
              'retry_requires_fifteen_minute_cooldown')
    fingerprint = c.r.fingerprint(request)
    directory = ROOT / '.local-validation' / 'complete-retries' / revision / component
    directory.mkdir(parents=True, exist_ok=True)
    ledger = directory / (failed_id + '.json')
    intent = {'failed_build': failed_id, 'request_sha256': fingerprint,
              'state': 'intent_recorded_before_post'}
    # Exclusive durable intent prevents a repeated local POST after a crash or
    # lost response. Cloud matching retains the existing cross-client guard.
    with ledger.open('x', encoding='utf-8') as output:
        json.dump(intent, output, sort_keys=True)
        output.flush()
        os.fsync(output.fileno())
    try:
        operation = c.r.decode(cloud.request(
            'https://cloudbuild.googleapis.com/v1/' + c.r.build_url(c.r.policy(), failed_id) + ':retry',
            {'projectId': c.r.policy()['project'], 'id': failed_id}))
        build_id = operation['metadata']['build']['id']
        c.require(build_id != failed_id, 'retry_did_not_create_distinct_execution')
        # Readback must match the same canonical request; no replacement source,
        # credentials, timeout, pool, Docker arguments or tags are accepted.
        replacement = matching(cloud, request)
        c.require(any(x['id'] == build_id for x in replacement), 'retry_readback_not_canonical')
        intent.update(state='submitted', build_id=build_id, operation=operation['name'])
        ledger.write_text(json.dumps(intent, sort_keys=True), encoding='utf-8')
        return {'status': 'retry_submitted', 'build_id': build_id,
                'retry_of': failed_id, 'request_sha256': fingerprint}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        recovered = [x for x in matching(cloud, request) if x['id'] not in {v['id'] for v in found}]
        c.require(len(recovered) == 1, 'retry_uncertain_do_not_resubmit')
        return {'status': 'recovered_builds', 'builds': recovered, 'resubmitted': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--configuration-revision', required=True)
    parser.add_argument('--component', choices=tuple(x for x in c.APPS if x != 'productcatalogservice'), required=True)
    parser.add_argument('--failed-build', required=True)
    args = parser.parse_args()
    try:
        c.reviewed(args.configuration_revision)
        with c.r.fetched(c.r.AML, c.r.REVISION) as source:
            plan = c.plans(source)[args.component]
        result = retry(c.r.Cloud(), args.configuration_revision, args.component, args.failed_build, plan)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print(json.dumps({'status': 'blocked', 'reason': 'controlled_retry_precondition_or_recovery_failed'}))
        return 3


if __name__ == '__main__':
    sys.exit(main())
