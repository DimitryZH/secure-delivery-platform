"""Pure Stage exercise guards. No credentials, cloud calls or execution CLI.

Callers must separately establish canonical-main review, trust, protected artifact
access, capacity, owner authorization and native approvals. These helpers neither
collect those proofs nor authorize a failed update or rollback.
"""
import copy
import re

PIPELINE = 'projects/sdp-gcp/locations/us-central1/deliveryPipelines/complete-shop'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def failed_update_documents(baseline):
    """Only Stage frontend readiness port and progress deadline may differ."""
    require(isinstance(baseline, list) and len(baseline) == 39, 'complete_stage_inventory_required')
    require(all(d['metadata'].get('namespace') == 'stage' for d in baseline), 'stage_only')
    frontends = [d for d in baseline if d['kind'] == 'Deployment' and d['metadata']['name'] == 'frontend']
    require(len(frontends) == 1, 'frontend_membership')
    original = frontends[0]
    require(original['spec']['replicas'] == 1 and original['spec']['strategy'] == {
        'type': 'RollingUpdate', 'rollingUpdate': {'maxSurge': 1, 'maxUnavailable': 0}}, 'availability_strategy')
    containers = original['spec']['template']['spec']['containers']
    require(len(containers) == 1 and re.fullmatch(r'[^@\s]+@sha256:[0-9a-f]{64}', containers[0]['image']), 'immutable_frontend')
    probe = containers[0]['readinessProbe']
    require(probe.get('httpGet', {}).get('port') == 8080 and probe['httpGet'].get('path') == '/_healthz', 'baseline_probe')
    require(original['spec'].get('progressDeadlineSeconds', 600) == 600, 'baseline_deadline')
    result = copy.deepcopy(baseline)
    frontend = next(d for d in result if d['kind'] == 'Deployment' and d['metadata']['name'] == 'frontend')
    frontend['spec']['template']['spec']['containers'][0]['readinessProbe']['httpGet']['port'] = 65535
    frontend['spec']['progressDeadlineSeconds'] = 180
    return result


def validate_failed_update(baseline, proposed):
    require(proposed == failed_update_documents(baseline), 'unreviewed_failure_delta')
    return {'validation': 'passed', 'target': 'stage', 'changed_deployments': ['frontend'],
            'readiness_port': 65535, 'progress_deadline_seconds': 180,
            'images_changed': False, 'execution_authorized': False}


def select_successful_rollout(rows, release, rollout_id):
    """Select the exact attempt; another success cannot mask a failed recovery."""
    require(re.fullmatch(re.escape(PIPELINE) + r'/releases/[a-z][a-z0-9-]{0,62}', release or ''), 'release_scope')
    require(re.fullmatch(r'[a-z][a-z0-9-]{0,62}', rollout_id or ''), 'rollout_id')
    name = release + '/rollouts/' + rollout_id
    selected = [r for r in rows if r.get('name') == name]
    require(len(selected) == 1, 'explicit_rollout_missing_or_duplicated')
    row = selected[0]
    require(row.get('targetId') == 'stage' and row.get('state') == 'SUCCEEDED'
            and row.get('approvalState') == 'APPROVED', 'approved_successful_stage_rollout_required')
    phases = row.get('phases', [])
    require(len(phases) == 1 and phases[0].get('id') == 'stable'
            and phases[0].get('state') == 'SUCCEEDED', 'stable_phase_required')
    job = phases[0].get('deploymentJobs', {}).get('deployJob', {})
    require(job.get('state') == 'SUCCEEDED' and job.get('id') == 'deploy', 'successful_deploy_job_required')
    suffix = name.split('/locations/', 1)[1] + '/jobRuns/'
    require(re.fullmatch(r'projects/(?:sdp-gcp|738317279206)/locations/' + re.escape(suffix)
                         + r'[a-zA-Z0-9-]+', job.get('jobRun', '')), 'deploy_job_attempt_binding')
    return row


def validate_recovery_link(failed, recovery):
    scope = re.escape(PIPELINE) + r'/releases/[a-z][a-z0-9-]{0,62}/rollouts/[a-z][a-z0-9-]{0,62}'
    require(all(re.fullmatch(scope, row.get('name', '')) for row in [failed, recovery]), 'recovery_resource_scope')
    require(failed.get('targetId') == recovery.get('targetId') == 'stage', 'recovery_target')
    require(failed.get('state') == 'FAILED' and failed.get('approvalState') == 'APPROVED', 'native_failed_rollout_required')
    require(recovery.get('rollbackOfRollout') == failed.get('name') and failed.get('name'), 'native_rollback_link')
    require(recovery.get('name') in failed.get('rolledBackByRollouts', []), 'native_rollback_backlink')
    require(failed['name'].split('/rollouts/')[0] != recovery['name'].split('/rollouts/')[0], 'different_release_required')
    return {'native_rollback_link': 'verified', 'execution_authorized': False}
