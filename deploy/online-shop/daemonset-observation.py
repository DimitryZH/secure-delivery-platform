"""Pure concurrency and convergence guards for an explicitly reviewed DaemonSet.

No executor, scheduling policy or authorization is provided. Callers supply the
reviewed spec, baseline Pods and node inventory; observations never simulate a
controller or infer success from an accepted API patch.
"""
import copy

TEMPLATE_GENERATION = 'deprecated.daemonset.template.generation'
POD_GENERATION = 'pod-template-generation'


def require(value, reason):
    if not value:
        raise ValueError(reason)


def controller(reference, current, *, resource_version=False, template_generation=None):
    for item in [reference, current]:
        require(item.get('kind', 'DaemonSet') == 'DaemonSet'
                and item.get('apiVersion', 'apps/v1') == 'apps/v1', 'daemonset_required')
        meta = item['metadata']
        require(all(meta.get(k) for k in ['namespace', 'name', 'uid', 'resourceVersion'])
                and not meta.get('deletionTimestamp'), 'controller_identity_required')
    for field in ['namespace', 'name', 'uid', 'labels', 'ownerReferences', 'finalizers']:
        require(reference['metadata'].get(field) == current['metadata'].get(field), 'controller_identity_or_metadata_changed')
    annotations = reference['metadata'].get('annotations')
    if template_generation is not None:
        require(type(template_generation) is int and template_generation > 0, 'expected_template_generation_required')
        annotations = copy.deepcopy(annotations or {})
        old = annotations.get(TEMPLATE_GENERATION, '')
        require(old.isdecimal() and str(int(old)) == old and 0 < int(old) <= template_generation, 'invalid_template_generation')
        # API-server-owned monotonic counter, not the ControllerRevision hash.
        # The caller binds the exact expected value to reviewed template writes.
        annotations[TEMPLATE_GENERATION] = str(template_generation)
    require(current['metadata'].get('annotations') == annotations, 'controller_annotations_changed')
    require(current['spec'] == reference['spec'], 'controller_spec_changed')
    if resource_version:
        require(current['metadata']['resourceVersion'] == reference['metadata']['resourceVersion'], 'stale_resource_version')


def conditional_spec_patch(reference, current, reviewed_spec):
    """Build CAS JSON Patch only; reviewed_spec still needs separate policy review."""
    controller(reference, current, resource_version=True)
    require(isinstance(reviewed_spec, dict) and reviewed_spec, 'reviewed_spec_required')
    return [{'op': 'test', 'path': '/metadata/uid', 'value': reference['metadata']['uid']},
            {'op': 'test', 'path': '/metadata/resourceVersion', 'value': reference['metadata']['resourceVersion']},
            {'op': 'test', 'path': '/spec', 'value': copy.deepcopy(reference['spec'])},
            {'op': 'replace', 'path': '/spec', 'value': copy.deepcopy(reviewed_spec)}]


def owned(pod, daemonset):
    refs = pod['metadata'].get('ownerReferences', [])
    return len(refs) == 1 and all(refs[0].get(k) == v for k, v in {
        'apiVersion': 'apps/v1', 'kind': 'DaemonSet', 'name': daemonset['metadata']['name'],
        'uid': daemonset['metadata']['uid'], 'controller': True}.items())


def matches(pod, daemonset):
    selector = daemonset['spec']['selector']
    # These guards intentionally support only the platform's exact label selector.
    require(set(selector) == {'matchLabels'} and selector['matchLabels'], 'unsupported_selector')
    labels = pod['metadata'].get('labels', {})
    return all(labels.get(k) == v for k, v in selector['matchLabels'].items())


def pod_inventory(pods, daemonset):
    result = {}
    uids = set()
    for pod in pods:
        if pod['metadata'].get('namespace') != daemonset['metadata']['namespace']:
            continue
        refs = pod['metadata'].get('ownerReferences', [])
        claimed = any(r.get('uid') == daemonset['metadata']['uid'] for r in refs)
        if not claimed and not matches(pod, daemonset):
            continue
        require(owned(pod, daemonset) and matches(pod, daemonset), 'pod_owner_or_selector_changed')
        meta = pod['metadata'];node = pod['spec'].get('nodeName')
        require(node and meta.get('uid') and not meta.get('deletionTimestamp'), 'pending_or_terminating_pod')
        require(node not in result and meta['uid'] not in uids, 'duplicate_pod_or_node')
        require(pod.get('status', {}).get('phase') == 'Running' and any(
            c['type'] == 'Ready' and c['status'] == 'True' for c in pod['status'].get('conditions', [])), 'pod_not_ready')
        names = {c['name'] for c in pod['spec']['containers']}
        statuses = pod['status'].get('containerStatuses', [])
        require(len(names) == len(pod['spec']['containers']) == len(statuses)
                and {c['name'] for c in statuses} == names and all(
                    c.get('ready') is True and c.get('started', True) is True
                    and c.get('state', {}).get('running') and c.get('imageID')
                    and isinstance(c.get('restartCount'), int) and c['restartCount'] >= 0
                    for c in statuses), 'containers_not_running_and_ready')
        result[node] = pod;uids.add(meta['uid'])
    return result


def convergence(reference, current, baseline_pods, observed_pods, *, absent_nodes=(),
                retained_nodes=(), replaced_nodes=(), require_updated=True, template_generation=None):
    """Verify exact Pod placement/spec/images and optional retained Pod identities.

    Updated counters are essential before enabling rolling updates after a
    template restoration. Ready/available alone can describe old OnDelete Pods.
    Baseline Pods are previously accepted native API objects, including defaults
    and controller-injected affinity; no admission-field normalization is hidden.
    """
    controller(reference, current, template_generation=template_generation)
    baseline = pod_inventory(baseline_pods, reference)
    actual = pod_inventory(observed_pods, current)
    hashes = {p['metadata'].get('labels', {}).get('controller-revision-hash') for p in baseline.values()}
    require(len(hashes) == 1 and all(isinstance(h, str) and h for h in hashes), 'accepted_revision_hash_required')
    absent, retained, replaced = set(absent_nodes), set(retained_nodes), set(replaced_nodes)
    require(baseline and absent <= baseline.keys() and retained <= baseline.keys() - absent
            and replaced <= baseline.keys() - absent and not retained & replaced, 'invalid_node_inventory')
    expected = baseline.keys() - absent
    require(expected and actual.keys() == expected, 'pod_node_inventory_changed')
    status = current['status'];count = len(expected)
    require(status.get('observedGeneration') == current['metadata']['generation'] and all(
        status.get(k) == count for k in ['desiredNumberScheduled', 'currentNumberScheduled',
                                      'numberReady', 'numberAvailable'])
        and status.get('numberMisscheduled', 0) == 0
        and status.get('numberUnavailable', 0) == 0, 'controller_not_converged')
    if require_updated:
        require(status.get('updatedNumberScheduled') == count, 'pods_not_at_current_revision')
    else:
        require(current['spec']['updateStrategy']['type'] == 'OnDelete', 'old_revision_requires_ondelete')
    for node, pod in actual.items():
        old = baseline[node]
        labels = copy.deepcopy(old['metadata'].get('labels'))
        if node in replaced:
            generation = current['metadata'].get('annotations', {}).get(TEMPLATE_GENERATION)
            if generation is not None:
                require(generation.isdecimal() and str(int(generation)) == generation and int(generation) > 0,
                        'invalid_template_generation')
                labels[POD_GENERATION] = generation
        # Hash and every non-generation label remain exactly bound to baseline.
        require(pod['metadata'].get('labels') == labels, 'pod_labels_changed')
        require(pod['spec'] == old['spec'] and all(pod['metadata'].get(k) == old['metadata'].get(k)
            for k in ['annotations', 'ownerReferences']), 'pod_spec_or_metadata_changed')
        before = {c['name']: c for c in old['status']['containerStatuses']}
        after = {c['name']: c for c in pod['status']['containerStatuses']}
        require(before.keys() == after.keys() and all(after[k]['imageID'] == before[k]['imageID'] for k in before), 'runtime_image_changed')
        if node in retained:
            require(pod['metadata']['uid'] == old['metadata']['uid'] and pod['metadata']['name'] == old['metadata']['name']
                    and all(after[k] == before[k] for k in before), 'retained_pod_replaced_or_restarted')
        else:
            require(all(c['restartCount'] == 0 for c in after.values()), 'replacement_pod_restarted')
        if node in replaced:
            require(pod['metadata']['uid'] != old['metadata']['uid'], 'replacement_pod_uid_unchanged')
    return {'daemonset_convergence': 'verified', 'nodes': sorted(actual),
            'updated_revision_required': require_updated, 'execution_authorized': False}


def restore_strategy_patch(original, current, baseline_pods, observed_pods, *,
                           retained_nodes=(), replaced_nodes=(), template_generation=None):
    """Enable the original rolling strategy only after exact template recovery.

    Template restoration must have converged while still OnDelete. This prevents
    a strategy change from rolling retained Pods which merely report Ready.
    """
    require(original['spec']['updateStrategy']['type'] == 'RollingUpdate', 'original_rolling_strategy_required')
    intermediate = copy.deepcopy(original)
    intermediate['spec']['updateStrategy'] = {'type': 'OnDelete'}
    convergence(intermediate, current, baseline_pods, observed_pods,
                retained_nodes=retained_nodes, replaced_nodes=replaced_nodes,
                template_generation=template_generation)
    return conditional_spec_patch(current, current, original['spec'])
