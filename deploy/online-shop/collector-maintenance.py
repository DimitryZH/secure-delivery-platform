"""Pure, bounded Dev Collector maintenance plans; no cloud client or executor.

Canonical baseline/security checks, exclusive delivery access, explicit owner
authorization and Stage native approvals are separate prerequisites. A window
observation is deliberately not complete-environment runtime acceptance.
"""
import copy
import re
from datetime import datetime, timedelta


def require(value, reason):
    if not value:
        raise ValueError(reason)


def utc(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(parsed.utcoffset() == timedelta(0), 'utc_required')
    return parsed


def identity(item):
    meta = item['metadata']
    return meta.get('namespace'), meta['name'], meta['uid']


def window_spec(original, node):
    require(original['updateStrategy'] == {
        'type': 'RollingUpdate', 'rollingUpdate': {'maxSurge': 0, 'maxUnavailable': 1}}, 'baseline_strategy')
    require('affinity' not in original['template']['spec'], 'baseline_affinity')
    result = copy.deepcopy(original)
    # Keep the two retained agents running with their original Pod templates.
    result['updateStrategy'] = {'type': 'OnDelete'}
    result['template']['spec']['affinity'] = {'nodeAffinity': {
        'requiredDuringSchedulingIgnoredDuringExecution': {'nodeSelectorTerms': [{
            'matchFields': [{'key': 'metadata.name', 'operator': 'NotIn', 'values': [node]}]}]}}}
    return result


def prepare(snapshot, excluded_node, observed_at, expires_at):
    """Bind a reviewed two-hour maximum window to one DS and three exact nodes."""
    start, end = utc(observed_at), utc(expires_at)
    require(start < end <= start + timedelta(hours=2), 'bounded_window_required')
    nodes = snapshot['nodes']['items']
    require(len(nodes) == 3 and len({n['metadata']['uid'] for n in nodes}) == 3, 'three_node_baseline')
    require(all(not n['spec'].get('unschedulable') and not n['spec'].get('taints') and any(
        c['type'] == 'Ready' and c['status'] == 'True' for c in n['status']['conditions']) for n in nodes), 'ready_nodes_required')
    selected = [n for n in nodes if n['metadata']['name'] == excluded_node]
    require(len(selected) == 1 and selected[0]['metadata']['labels']['cloud.google.com/gke-nodepool'] == 'default-pool', 'default_node_only')
    agents = [d for d in snapshot['daemonsets']['items'] if d['metadata'].get('namespace') == 'dev']
    require(len(agents) == 1, 'one_dev_daemonset_required')
    ds = copy.deepcopy(agents[0])
    # Kubernetes list items can omit TypeMeta; their collection supplies kind.
    ds.setdefault('kind', 'DaemonSet')
    require(ds['kind'] == 'DaemonSet' and ds['metadata']['name'] == 'catalog-collector' and not ds['metadata'].get('ownerReferences'), 'collector_scope')
    labels = ds['metadata']['labels']
    require(labels.get('deploy.cloud.google.com/delivery-pipeline-id') == 'complete-shop'
            and labels.get('deploy.cloud.google.com/target-id') == 'dev', 'delivery_owner')
    require(ds['metadata'].get('resourceVersion'), 'resource_version_required')
    require(ds['status']['observedGeneration'] == ds['metadata']['generation'] and all(
        ds['status'].get(k) == 3 for k in ['desiredNumberScheduled', 'numberReady', 'numberAvailable']), 'healthy_agent_baseline')
    containers = ds['spec']['template']['spec']['containers']
    require(len(containers) == 1 and re.fullmatch(r'[^@\s]+@sha256:[0-9a-f]{64}', containers[0]['image']), 'immutable_collector')
    require(containers[0]['resources']['requests'] == {'cpu': '300m', 'memory': '512Mi'}, 'reviewed_collector_budget')
    pods = [p for p in snapshot['pods']['items'] if p['metadata'].get('namespace') == 'dev']
    collector_pods = [p for p in pods if p['metadata']['labels'].get('app') == 'catalog-collector']
    require(len(collector_pods) == 3 and {p['spec'].get('nodeName') for p in collector_pods}
            == {n['metadata']['name'] for n in nodes}, 'one_agent_per_node')
    require(all(p['spec'].get('nodeName') != excluded_node for p in pods if p not in collector_pods), 'dev_workload_on_excluded_node')
    for pod in collector_pods:
        owners = pod['metadata'].get('ownerReferences', [])
        require(len(owners) == 1 and owners[0].get('uid') == ds['metadata']['uid']
                and owners[0].get('kind') == 'DaemonSet' and owners[0].get('controller') is True, 'agent_controller_binding')
    require(all(p.get('status', {}).get('phase') == 'Running' and any(c['type'] == 'Ready' and c['status'] == 'True'
        for c in p['status'].get('conditions', [])) for p in pods), 'healthy_dev_baseline')
    controllers = [dict(copy.deepcopy(d), kind=d.get('kind', 'DaemonSet' if field == 'daemonsets' else 'Deployment'))
                   for field in ['deployments', 'daemonsets'] for d in snapshot[field]['items']
                   if d['metadata'].get('namespace') == 'dev']
    plan = {'version': 1, 'observed_at': observed_at, 'expires_at': expires_at,
            'excluded_node': excluded_node, 'nodes': [(n['metadata']['name'], n['metadata']['uid']) for n in nodes],
            'daemonset': copy.deepcopy(ds), 'dev_controllers': controllers,
            'retained_dev_pods': [copy.deepcopy(p) for p in pods if p not in collector_pods or p['spec']['nodeName'] != excluded_node]}
    window_spec(ds['spec'], excluded_node)
    return plan


def patch(plan, current, observed_at, *, restore=False):
    """Return atomic JSON Patch with UID/RV/full-spec tests; never send it."""
    baseline = plan['daemonset']
    if not restore:
        require(utc(plan['observed_at']) <= utc(observed_at) < utc(plan['expires_at']), 'window_expired_or_not_started')
    require(identity(current) == identity(baseline), 'controller_replaced')
    require(current.get('kind', 'DaemonSet') == 'DaemonSet' and current['metadata'].get('resourceVersion'), 'controller_scope')
    before = window_spec(baseline['spec'], plan['excluded_node']) if restore else baseline['spec']
    after = baseline['spec'] if restore else window_spec(baseline['spec'], plan['excluded_node'])
    require(current['spec'] == before, 'unexpected_spec_drift')
    if not restore:
        require(current['metadata']['resourceVersion'] == baseline['metadata']['resourceVersion'], 'stale_plan')
    return [{'op': 'test', 'path': '/metadata/uid', 'value': baseline['metadata']['uid']},
            {'op': 'test', 'path': '/metadata/resourceVersion', 'value': current['metadata']['resourceVersion']},
            {'op': 'test', 'path': '/spec', 'value': copy.deepcopy(before)},
            {'op': 'replace', 'path': '/spec/updateStrategy', 'value': copy.deepcopy(after['updateStrategy'])},
            ({'op': 'remove', 'path': '/spec/template/spec/affinity'} if restore else {
                'op': 'add', 'path': '/spec/template/spec/affinity', 'value': copy.deepcopy(after['template']['spec']['affinity'])})]


def validate_window(plan, snapshot, observed_at):
    """Require exactly one absent agent, unchanged Dev workloads and two agents.

    Stage/Prod security and full runtime are checked with their canonical guards.
    No Pod is removed from a real capacity snapshot by this validator.
    """
    require(utc(plan['observed_at']) <= utc(observed_at) < utc(plan['expires_at']), 'window_expired_or_not_started')
    require(sorted((n['metadata']['name'], n['metadata']['uid']) for n in snapshot['nodes']['items'])
            == sorted(tuple(x) for x in plan['nodes']), 'node_identity_changed')
    expected = plan['dev_controllers']
    actual = [d for field in ['deployments', 'daemonsets'] for d in snapshot[field]['items']
              if d['metadata'].get('namespace') == 'dev']
    require({identity(d) for d in actual} == {identity(d) for d in expected}, 'dev_controller_inventory_changed')
    for original in expected:
        current = next(d for d in actual if identity(d) == identity(original))
        wanted = window_spec(original['spec'], plan['excluded_node']) if original['kind'] == 'DaemonSet' else original['spec']
        require(current['spec'] == wanted, 'dev_controller_spec_changed')
        if original['kind'] == 'DaemonSet':
            require(current['status']['observedGeneration'] == current['metadata']['generation'] and all(
                current['status'].get(k) == 2 for k in ['desiredNumberScheduled', 'numberReady', 'numberAvailable'])
                and not current['status'].get('numberMisscheduled', 0), 'two_agents_not_ready')
    pods = [p for p in snapshot['pods']['items'] if p['metadata'].get('namespace') == 'dev']
    require({identity(p) for p in pods} == {identity(p) for p in plan['retained_dev_pods']}, 'dev_pod_inventory_changed')
    for old in plan['retained_dev_pods']:
        current = next(p for p in pods if identity(p) == identity(old))
        require(current['spec'] == old['spec'] and current['metadata']['labels'] == old['metadata']['labels']
                and current['metadata'].get('annotations') == old['metadata'].get('annotations'), 'retained_pod_changed')
        require(current['status']['phase'] == 'Running' and any(c['type'] == 'Ready' and c['status'] == 'True'
            for c in current['status'].get('conditions', [])), 'retained_pod_unhealthy')
        require(current['status'].get('containerStatuses') == old['status'].get('containerStatuses'), 'retained_container_changed')
    return {'maintenance_window': 'verified', 'dev_collectors': 2, 'excluded_node': plan['excluded_node'],
            'complete_dev_runtime_acceptance': False, 'execution_authorized': False}
