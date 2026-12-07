"""Native observation fixtures, not a simulation of the DaemonSet controller."""
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('daemonset_observation', ROOT / 'deploy/online-shop/daemonset-observation.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


def baseline():
    ds = {'metadata': {'namespace': 'example', 'name': 'agent', 'uid': 'ds-uid',
                      'resourceVersion': '100', 'generation': 1, 'labels': {'app': 'agent'},
                      'annotations': {g.TEMPLATE_GENERATION: '1'}},
          'spec': {'selector': {'matchLabels': {'app': 'agent'}},
                   'updateStrategy': {'type': 'RollingUpdate', 'rollingUpdate': {'maxSurge': 0, 'maxUnavailable': 1}},
                   'template': {'metadata': {'labels': {'app': 'agent'}}, 'spec': {
                       'containers': [{'name': 'agent', 'image': 'registry/agent@sha256:' + 'a'*64,
                                       'resources': {'requests': {'cpu': '100m', 'memory': '128Mi'}},
                                       'securityContext': {'allowPrivilegeEscalation': False}}]}}},
          'status': {'observedGeneration': 1, 'desiredNumberScheduled': 3, 'currentNumberScheduled': 3,
                     'updatedNumberScheduled': 3, 'numberReady': 3, 'numberAvailable': 3,
                     'numberMisscheduled': 0, 'numberUnavailable': 0}}
    pods = []
    for node in ['node-a', 'node-b', 'node-c']:
        pod = copy.deepcopy(ds['spec']['template'])
        pod['metadata'].update(namespace='example', name='agent-'+node, uid='pod-'+node,
            ownerReferences=[{'apiVersion':'apps/v1', 'kind':'DaemonSet', 'name':'agent', 'uid':'ds-uid', 'controller':True}])
        pod['metadata']['labels']['controller-revision-hash'] = 'original-hash'
        pod['metadata']['labels'][g.POD_GENERATION] = '1'
        pod['spec'].update(nodeName=node, affinity={'nodeAffinity': {'requiredDuringSchedulingIgnoredDuringExecution': {
            'nodeSelectorTerms': [{'matchFields': [{'key':'metadata.name', 'operator':'In', 'values':[node]}]}]}}})
        pod['status'] = {'phase':'Running', 'conditions':[{'type':'Ready','status':'True'}],
            'containerStatuses':[{'name':'agent', 'imageID':'registry/agent@sha256:'+'a'*64, 'ready':True,
                                  'started':True, 'restartCount':0, 'state':{'running':{'startedAt':'2026-01-01T00:00:00Z'}}}]}
        pods.append(pod)
    return ds, pods


def ondelete(ds, *, restored=False):
    result = copy.deepcopy(ds)
    result['metadata'].update(resourceVersion='200', generation=2)
    result['spec']['updateStrategy'] = {'type':'OnDelete'}
    result['metadata']['annotations'][g.TEMPLATE_GENERATION] = '3' if restored else '2'
    if not restored:
        result['spec']['template']['spec']['affinity'] = {'nodeAffinity': {
            'requiredDuringSchedulingIgnoredDuringExecution': {'nodeSelectorTerms': [{
                'matchFields': [{'key':'metadata.name','operator':'NotIn','values':['node-c']}]}]}}}
    result['status'].update(observedGeneration=2, desiredNumberScheduled=3 if restored else 2,
        currentNumberScheduled=3 if restored else 2, numberReady=3 if restored else 2,
        numberAvailable=3 if restored else 2, updatedNumberScheduled=3 if restored else 0)
    return result


class ConditionalPatch(unittest.TestCase):
    def test_uid_rv_full_spec_tests_precede_replacement_and_inputs_are_not_mutated(self):
        ds, _ = baseline();saved = copy.deepcopy(ds);desired = ondelete(ds)['spec']
        edits = g.conditional_spec_patch(ds, copy.deepcopy(ds), desired)
        self.assertEqual([x['path'] for x in edits], ['/metadata/uid', '/metadata/resourceVersion', '/spec', '/spec'])
        self.assertEqual([x['op'] for x in edits], ['test','test','test','replace'])
        self.assertEqual(ds, saved)
        edits[-1]['value']['template']['spec']['containers'][0]['image'] = 'changed'
        self.assertNotEqual(edits[-1]['value'], desired)

    def test_wrong_uid_rv_namespace_api_kind_metadata_or_spec_fails_closed(self):
        ds, _ = baseline()
        for field in ['uid', 'resourceVersion', 'namespace', 'kind', 'apiVersion', 'labels', 'annotations', 'ownerReferences', 'finalizers', 'spec', 'deleting']:
            current = copy.deepcopy(ds)
            if field in ['uid','resourceVersion','namespace']:current['metadata'][field] = 'changed'
            elif field in ['kind','apiVersion']:current[field] = 'changed'
            elif field in ['labels','annotations']:current['metadata'][field] = {'changed':'true'}
            elif field in ['ownerReferences','finalizers']:current['metadata'][field] = ['changed']
            elif field == 'deleting':current['metadata']['deletionTimestamp'] = '2026-01-01T00:00:00Z'
            else:current['spec']['template']['spec']['containers'][0]['resources']['requests']['cpu'] = '1m'
            with self.subTest(field=field), self.assertRaises(ValueError):g.conditional_spec_patch(ds, current, ds['spec'])


class Convergence(unittest.TestCase):
    def setUp(self):
        self.original, self.pods = baseline()
        self.window = ondelete(self.original)
        self.retained = self.pods[:2]

    def test_old_ondelete_pods_are_preserved_without_claiming_updated_revision(self):
        result = g.convergence(self.window, self.window, self.pods, self.retained,
            absent_nodes=['node-c'], retained_nodes=['node-a','node-b'], require_updated=False)
        self.assertFalse(result['updated_revision_required'])
        self.assertFalse(result['execution_authorized'])
        with self.assertRaises(ValueError):g.convergence(self.window, self.window, self.pods,
            self.retained, absent_nodes=['node-c'])

    def test_excluded_pod_still_present_or_terminating_cannot_free_capacity(self):
        for terminating in [False, True]:
            pods = copy.deepcopy(self.pods)
            if terminating:pods[-1]['metadata']['deletionTimestamp'] = '2026-01-01T00:00:00Z'
            with self.subTest(terminating=terminating), self.assertRaises(ValueError):
                g.convergence(self.window, self.window, self.pods, pods, absent_nodes=['node-c'], require_updated=False)

    def test_retained_agent_replacement_restart_or_any_spec_change_is_rejected(self):
        for field in ['uid','name','restart','image','resources','affinity','security','revision','ready','running','duplicate','owner','orphan']:
            pods = copy.deepcopy(self.retained);p = pods[0]
            if field in ['uid','name']:p['metadata'][field] = 'changed'
            elif field == 'restart':p['status']['containerStatuses'][0]['restartCount'] += 1
            elif field == 'image':p['status']['containerStatuses'][0]['imageID'] = 'wrong'
            elif field == 'resources':p['spec']['containers'][0]['resources']['requests']['cpu'] = '1m'
            elif field == 'affinity':p['spec']['affinity'] = {}
            elif field == 'security':p['spec']['containers'][0]['securityContext'] = {}
            elif field == 'revision':p['metadata']['labels']['controller-revision-hash'] = 'new-hash'
            elif field == 'ready':p['status']['conditions'] = []
            elif field == 'running':p['status']['containerStatuses'][0]['state'] = {'waiting':{}}
            elif field == 'duplicate':pods.append(copy.deepcopy(p))
            elif field == 'owner':p['metadata']['ownerReferences'][0]['uid'] = 'foreign'
            else:p['metadata']['ownerReferences'] = []
            with self.subTest(field=field), self.assertRaises(ValueError):g.convergence(
                self.window,self.window,self.pods,pods,absent_nodes=['node-c'],retained_nodes=['node-a','node-b'],require_updated=False)

    def test_status_counters_generation_and_misscheduling_are_not_readiness_shortcuts(self):
        for field in ['observedGeneration','desiredNumberScheduled','currentNumberScheduled','numberReady',
                      'numberAvailable','numberMisscheduled','numberUnavailable']:
            current = copy.deepcopy(self.window);current['status'][field] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):g.convergence(
                self.window,current,self.pods,self.retained,absent_nodes=['node-c'],require_updated=False)

    def test_new_pending_or_extra_owned_pod_is_rejected(self):
        for field in ['pending','extra']:
            pods = copy.deepcopy(self.retained)
            if field == 'pending':pods[0]['spec'].pop('nodeName')
            else:
                pods.append(copy.deepcopy(self.pods[-1]));pods[-1]['metadata']['labels'] = {}
            with self.subTest(field=field), self.assertRaises(ValueError):g.convergence(
                self.window,self.window,self.pods,pods,absent_nodes=['node-c'],require_updated=False)


class Restoration(unittest.TestCase):
    def setUp(self):
        self.original, self.baseline_pods = baseline()
        self.intermediate = ondelete(self.original, restored=True)
        self.pods = copy.deepcopy(self.baseline_pods)
        self.pods[-1]['metadata'].update(uid='replacement-c', name='replacement-c')
        self.pods[-1]['metadata']['labels'][g.POD_GENERATION] = '3'

    def restore(self, ds=None, pods=None):
        return g.restore_strategy_patch(self.original, self.intermediate if ds is None else ds,
            self.baseline_pods, self.pods if pods is None else pods,
            retained_nodes=['node-a','node-b'],replaced_nodes=['node-c'], template_generation=3)

    def test_exact_template_and_three_updated_agents_required_before_rolling_strategy(self):
        for field in ['still_excluded','missing','unready','not_updated','wrong_revision','retained_uid','old_uid']:
            ds = copy.deepcopy(self.intermediate);pods = copy.deepcopy(self.pods)
            if field == 'still_excluded':ds = ondelete(self.original)
            elif field == 'missing':pods.pop()
            elif field == 'unready':pods[-1]['status']['containerStatuses'][0]['ready'] = False
            elif field == 'not_updated':ds['status']['updatedNumberScheduled'] = 2
            elif field == 'wrong_revision':pods[-1]['metadata']['labels']['controller-revision-hash'] = 'collision-hash'
            elif field == 'retained_uid':pods[0]['metadata']['uid'] = 'replacement-a'
            else:pods[-1]['metadata']['uid'] = self.baseline_pods[-1]['metadata']['uid']
            with self.subTest(field=field), self.assertRaises(ValueError):self.restore(ds,pods)

    def test_strategy_restore_is_exact_and_final_observation_still_required(self):
        edits = self.restore()
        self.assertEqual(edits[1]['value'], '200')
        self.assertEqual(edits[-1]['value'], self.original['spec'])
        final = copy.deepcopy(self.intermediate)
        final['spec'] = copy.deepcopy(edits[-1]['value'])
        final['metadata'].update(generation=3, resourceVersion='300')
        with self.assertRaises(ValueError):g.convergence(self.original,final,self.baseline_pods,self.pods)
        final['status']['observedGeneration'] = 3
        self.assertEqual(g.convergence(self.original,final,self.baseline_pods,self.pods,
            retained_nodes=['node-a','node-b'],replaced_nodes=['node-c'], template_generation=3)['nodes'], ['node-a','node-b','node-c'])
        final['spec']['template']['spec']['affinity'] = {}
        with self.assertRaises(ValueError):g.convergence(self.original,final,self.baseline_pods,self.pods)

    def test_reused_hash_with_native_generation_metadata_is_not_a_deadlock(self):
        self.assertEqual({p['metadata']['labels']['controller-revision-hash'] for p in self.pods}, {'original-hash'})
        self.assertEqual([p['metadata']['labels'][g.POD_GENERATION] for p in self.pods], ['1','1','3'])
        self.assertEqual(self.intermediate['metadata']['annotations'][g.TEMPLATE_GENERATION], '3')
        self.assertEqual(self.restore()[-1]['value'], self.original['spec'])
        # Only this explicitly expected native controller counter may differ.
        with self.assertRaises(ValueError):g.restore_strategy_patch(self.original,self.intermediate,
            self.baseline_pods,self.pods,retained_nodes=['node-a','node-b'],replaced_nodes=['node-c'])

    def test_generation_exception_does_not_allow_relabeling_or_unrelated_drift(self):
        for field in ['copied_old_generation','wrong_generation','retained_generation','hash','other_label','annotation','counter','missing_hash']:
            ds = copy.deepcopy(self.intermediate);pods = copy.deepcopy(self.pods);base = copy.deepcopy(self.baseline_pods)
            if field == 'copied_old_generation':pods[-1]['metadata']['labels'][g.POD_GENERATION] = '1'
            elif field == 'wrong_generation':pods[-1]['metadata']['labels'][g.POD_GENERATION] = '4'
            elif field == 'retained_generation':pods[0]['metadata']['labels'][g.POD_GENERATION] = '3'
            elif field == 'hash':pods[-1]['metadata']['labels']['controller-revision-hash'] = 'wrong'
            elif field == 'other_label':pods[-1]['metadata']['labels']['new-label'] = 'wrong'
            elif field == 'annotation':ds['metadata']['annotations']['release-identity'] = 'wrong'
            elif field == 'counter':ds['metadata']['annotations'][g.TEMPLATE_GENERATION] = '4'
            else:
                for p in base + pods:p['metadata']['labels'].pop('controller-revision-hash')
            with self.subTest(field=field), self.assertRaises(ValueError):g.restore_strategy_patch(
                self.original,ds,base,pods,retained_nodes=['node-a','node-b'],replaced_nodes=['node-c'],template_generation=3)


if __name__ == '__main__':
    unittest.main()
