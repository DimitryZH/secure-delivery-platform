"""Bounded maintenance planning regressions; no Kubernetes client or writes."""
import copy
import importlib.util
import unittest
from itertools import product
from test_unified_release import ROOT, RECORD, REFS, REV, snapshot, u

spec = importlib.util.spec_from_file_location('collector_maintenance', ROOT / 'deploy/online-shop/collector-maintenance.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
START = '2026-12-07T15:00:00Z'
END = '2026-12-07T17:00:00Z'


def baseline():
    state = snapshot('dev')
    for node in state['nodes']['items']:
        node['metadata']['uid'] = 'uid-' + node['metadata']['name']
        node['metadata']['labels']['cloud.google.com/gke-nodepool'] = (
            'default-pool' if node['metadata']['name'] == 'default-node' else node['metadata']['name'])
    state['daemonsets']['items'][0]['metadata']['resourceVersion'] = '100'
    for pod in state['pods']['items']:
        pod['metadata']['uid'] = 'uid-' + pod['metadata']['name']
    return state


def during(plan, state):
    result = copy.deepcopy(state)
    ds = result['daemonsets']['items'][0]
    ds['spec'] = m.window_spec(ds['spec'], 'default-node')
    ds['metadata'].update(generation=2, resourceVersion='110')
    ds['status'].update(observedGeneration=2, desiredNumberScheduled=2, numberReady=2, numberAvailable=2)
    result['pods']['items'] = [p for p in result['pods']['items'] if not (
        p['metadata']['labels']['app'] == 'catalog-collector' and p['spec']['nodeName'] == 'default-node')]
    return result


class Maintenance(unittest.TestCase):
    def setUp(self):
        self.state = baseline()
        self.plan = m.prepare(self.state, 'default-node', START, END)
        self.window = during(self.plan, self.state)

    def test_only_affinity_and_strategy_change_with_atomic_preconditions(self):
        saved = copy.deepcopy(self.state)
        edits = m.patch(self.plan, self.state['daemonsets']['items'][0], START)
        self.assertEqual([x['path'] for x in edits[:3]], ['/metadata/uid', '/metadata/resourceVersion', '/spec'])
        self.assertTrue(all(x['op'] == 'test' for x in edits[:3]))
        self.assertEqual([x['path'] for x in edits[3:]], ['/spec/updateStrategy', '/spec/template/spec/affinity'])
        self.assertEqual(edits[3]['value'], {'type': 'OnDelete'})
        self.assertEqual(self.state, saved)
        result = m.validate_window(self.plan, self.window, START)
        self.assertFalse(result['execution_authorized'])
        self.assertFalse(result['complete_dev_runtime_acceptance'])

    def test_expired_window_blocks_execution_but_not_exact_restoration_plan(self):
        for time in [END, '2026-12-07T14:59:59Z']:
            with self.assertRaises(ValueError):m.validate_window(self.plan, self.window, time)
            with self.assertRaises(ValueError):m.patch(self.plan, self.state['daemonsets']['items'][0], time)
        edits = m.patch(self.plan, self.window['daemonsets']['items'][0], END, restore=True)
        self.assertEqual(edits[-1], {'op': 'remove', 'path': '/spec/template/spec/affinity'})
        self.assertEqual(edits[-2]['value'], self.state['daemonsets']['items'][0]['spec']['updateStrategy'])
        restored = copy.deepcopy(self.window['daemonsets']['items'][0]['spec'])
        restored['updateStrategy'] = edits[-2]['value']
        del restored['template']['spec']['affinity']
        self.assertEqual(restored, self.plan['daemonset']['spec'])

    def test_native_list_items_without_type_meta_are_supported(self):
        state = baseline()
        for field in ['deployments', 'daemonsets']:
            for item in state[field]['items']:
                item.pop('kind', None)
                item.pop('apiVersion', None)
        plan = m.prepare(state, 'default-node', START, END)
        self.assertEqual(plan['daemonset']['kind'], 'DaemonSet')
        m.patch(plan, state['daemonsets']['items'][0], START)
        m.validate_window(plan, during(plan, state), START)

    def test_resource_version_uid_or_unrelated_drift_blocks_forward_and_restore(self):
        for restore in [False, True]:
            for field in ['uid', 'image', 'requests', 'selector', 'strategy']:
                ds = copy.deepcopy((self.window if restore else self.state)['daemonsets']['items'][0])
                if field == 'uid':ds['metadata']['uid'] = 'replacement'
                elif field == 'image':ds['spec']['template']['spec']['containers'][0]['image'] = 'untrusted:tag'
                elif field == 'requests':ds['spec']['template']['spec']['containers'][0]['resources']['requests']['cpu'] = '1m'
                elif field == 'selector':ds['spec']['template']['spec']['nodeSelector'] = {}
                else:ds['spec']['updateStrategy'] = {'type': 'RollingUpdate'}
                with self.subTest(restore=restore, field=field), self.assertRaises(ValueError):
                    m.patch(self.plan, ds, START, restore=restore)
        ds = copy.deepcopy(self.state['daemonsets']['items'][0]);ds['metadata']['resourceVersion'] = 'new'
        with self.assertRaises(ValueError):m.patch(self.plan, ds, START)

    def test_inventory_coverage_security_and_retained_agent_fail_closed(self):
        for field in ['agent_present', 'extra_pod', 'pod_replaced', 'pod_unready', 'imageid', 'controller_spec', 'node_uid', 'status', 'affinity']:
            state = copy.deepcopy(self.window)
            if field == 'agent_present':state['pods']['items'] = copy.deepcopy(self.state['pods']['items'])
            elif field == 'extra_pod':state['pods']['items'].append(copy.deepcopy(state['pods']['items'][0]));state['pods']['items'][-1]['metadata']['uid'] = 'extra'
            elif field == 'pod_replaced':state['pods']['items'][0]['metadata']['uid'] = 'replacement'
            elif field == 'pod_unready':state['pods']['items'][0]['status']['conditions'] = []
            elif field == 'imageid':state['pods']['items'][0]['status']['containerStatuses'][0]['imageID'] = 'other'
            elif field == 'controller_spec':state['deployments']['items'][0]['spec']['replicas'] = 0
            elif field == 'node_uid':state['nodes']['items'][0]['metadata']['uid'] = 'replacement'
            elif field == 'status':state['daemonsets']['items'][0]['status']['numberReady'] = 1
            else:state['daemonsets']['items'][0]['spec']['template']['spec']['affinity'] = {}
            with self.subTest(field=field), self.assertRaises(ValueError):m.validate_window(self.plan, state, START)

    def test_no_stage_prod_agent_or_uncovered_dev_workload_can_be_selected(self):
        for field in ['namespace', 'owner', 'strategy', 'affinity', 'uncovered', 'long_window', 'node', 'not_ready']:
            state = baseline();ds = state['daemonsets']['items'][0]
            if field == 'namespace':ds['metadata']['namespace'] = 'prod'
            elif field == 'owner':ds['metadata']['labels']['deploy.cloud.google.com/delivery-pipeline-id'] = 'catalog-dev'
            elif field == 'strategy':ds['spec']['updateStrategy']['rollingUpdate']['maxSurge'] = 1
            elif field == 'affinity':ds['spec']['template']['spec']['affinity'] = {}
            elif field == 'uncovered':state['pods']['items'][0]['spec']['nodeName'] = 'default-node'
            elif field == 'not_ready':state['nodes']['items'][0]['status']['conditions'] = []
            with self.subTest(field=field), self.assertRaises(ValueError):m.prepare(
                state, 'dev-node' if field == 'node' else 'default-node', START,
                '2026-12-07T17:00:01Z' if field == 'long_window' else END)


def shared_capacity_fixture():
    state = baseline()
    for env in ['stage', 'prod']:
        other = snapshot(env)
        for key in ['pods', 'deployments', 'daemonsets']:
            state[key]['items'] += other[key]['items']
    for node in state['nodes']['items']:
        node['status']['allocatable'].update(cpu='1930m' if node['metadata']['name'] == 'default-node' else '3920m', memory='6Gi' if node['metadata']['name'] == 'default-node' else '13Gi')
    for pod in state['pods']['items']:
        env = pod['metadata']['namespace'];app = pod['metadata']['labels']['app']
        if app == 'catalog-collector':continue
        pod['spec']['nodeName'] = ('dev-node' if env == 'dev' else 'default-node' if
            (env == 'stage' and app in ['frontend', 'currencyservice', 'recommendationservice']) or
            (env == 'prod' and app in ['emailservice', 'paymentservice']) else 'internal-node')
    # Systems and all other DaemonSets remain charged at their actual nodes.
    for node, cpu, slots, memory in [('dev-node',409,9,835), ('internal-node',409,9,835), ('default-node',876,22,1625)]:
        for index in range(slots):
            state['pods']['items'].append({'metadata':{'namespace':'system', 'name':node+str(index), 'labels':{}},
                'spec':{'nodeName':node, 'containers':[{'resources':{'requests':{
                    'cpu':str(cpu if index == 0 else 0)+'m', 'memory':str(memory if index == 0 else 0)+'Mi'}}}]},
                'status':{'phase':'Running'}})
    return state


class CapacityRegression(unittest.TestCase):
    def setUp(self):
        self.state = shared_capacity_fixture()
        self.docs = u.render(RECORD, REV, REFS, 'stage')

    def test_deployment_suspension_cannot_fix_agent_constrained_node(self):
        self.assertFalse(u.capacity(self.state, self.docs, 'stage')['capacity_ready'])
        state = copy.deepcopy(self.state)
        state['pods']['items'] = [p for p in state['pods']['items'] if not (
            p['metadata']['namespace'] == 'dev' and p['metadata']['labels'].get('app') != 'catalog-collector')]
        self.assertFalse(u.capacity(state, self.docs, 'stage')['capacity_ready'])

    def test_one_agent_exclusion_preserves_reserves_and_all_recovery_placements(self):
        state = copy.deepcopy(self.state)
        state['pods']['items'] = [p for p in state['pods']['items'] if not (
            p['metadata']['namespace'] == 'dev' and p['metadata']['labels'].get('app') == 'catalog-collector'
            and p['spec']['nodeName'] == 'default-node')]
        guard = u.capacity(state, self.docs, 'stage')
        self.assertTrue(guard['capacity_ready'])
        self.assertEqual(guard['per_node_headroom_cpu_m'], 100)
        self.assertEqual(guard['recreate_placement_scenarios'], 4)
        front = next(p for p in state['pods']['items'] if p['metadata']['namespace'] == 'stage'
                     and p['metadata']['labels'].get('app') == 'frontend')
        for count in [1, 2]:
            for placement in product(['dev-node','internal-node','default-node'], repeat=count):
                residual = copy.deepcopy(state)
                for index, node in enumerate(placement):
                    pod = copy.deepcopy(front);pod['metadata']['name'] = 'residual-'+str(index)
                    pod['metadata']['deletionTimestamp'] = START
                    pod['spec']['nodeName'] = node
                    pod['status']['conditions'] = [{'type':'Ready','status':'False'}]
                    residual['pods']['items'].append(pod)
                with self.subTest(placement=placement):
                    self.assertTrue(u.capacity(residual, self.docs, 'stage')['capacity_ready'])
        self.assertEqual(len(state['pods']['items']), len(self.state['pods']['items'])-1)


if __name__ == '__main__':
    unittest.main()
