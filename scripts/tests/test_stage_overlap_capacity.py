"""Offline placement regression: extra nodes cannot unpin an existing Redis Pod."""
import copy
import unittest
from test_unified_release import RECORD, REFS, REV, snapshot, u


def constrained_snapshot():
    state = snapshot('stage')
    for node in state['nodes']['items']:
        name = node['metadata']['name']
        node['status']['allocatable'].update(
            cpu='1930m' if name == 'default-node' else '3920m', memory='8Gi')
    for pod in state['pods']['items']:
        if pod['metadata']['labels']['app'] != 'catalog-collector':
            pod['spec']['nodeName'] = ('dev-node' if pod['metadata']['labels']['app'] == 'redis-cart'
                                       else 'internal-node')
    # Aggregate foreign requests; all old Stage Pods remain at their actual
    # fixture locations. No speculative repacking is credited to the guard.
    for node, cpu in [('dev-node', 3685), ('internal-node', 700), ('default-node', 1000)]:
        state['pods']['items'].append({'metadata': {'namespace': 'foreign', 'labels': {'app': 'reserved'}},
            'spec': {'nodeName': node, 'containers': [{'resources': {'requests': {'cpu': str(cpu) + 'm', 'memory': '512Mi'}}}]},
            'status': {'phase': 'Running'}})
    return state


class StageOverlap(unittest.TestCase):
    def setUp(self):
        self.docs = u.render(RECORD, REV, REFS, 'stage')

    def test_full_overlap_blocks_when_pinned_node_has_only_35m_free(self):
        budget = u.capacity(constrained_snapshot(), self.docs, 'stage')
        self.assertFalse(budget['capacity_ready'])
        self.assertGreater(budget['unscheduled_budget_items'], 0)
        self.assertEqual(budget['unassigned_pods'], 0)

    def test_adding_an_empty_node_does_not_move_pinned_old_pods(self):
        state = constrained_snapshot()
        extra = copy.deepcopy(state['nodes']['items'][-1])
        extra['metadata']['name'] = 'extra-default-node'
        state['nodes']['items'].append(extra)
        self.assertFalse(u.capacity(state, self.docs, 'stage')['capacity_ready'])

    def test_conservative_larger_node_floor_passes_forward(self):
        state = constrained_snapshot()
        state['nodes']['items'][0]['status']['allocatable']['cpu'] = '5800m'
        budget = u.capacity(state, self.docs, 'stage')
        self.assertTrue(budget['capacity_ready'])
        self.assertEqual(budget['per_node_headroom_cpu_m'], 100)
        self.assertEqual(budget['recreate_placement_scenarios'], 4)

    def test_recovery_keeps_failed_frontend_and_rollback_surge_charged(self):
        for node in ['dev-node', 'internal-node', 'default-node']:
            state = constrained_snapshot()
            state['nodes']['items'][0]['status']['allocatable']['cpu'] = '5800m'
            extra = copy.deepcopy(next(p for p in state['pods']['items']
                                       if p['metadata']['labels']['app'] == 'frontend'))
            extra['metadata']['name'] = 'failed-frontend'
            extra['spec']['nodeName'] = node
            extra['status']['conditions'] = [{'type': 'Ready', 'status': 'False'}]
            state['pods']['items'].append(extra)
            with self.subTest(node=node):
                self.assertTrue(u.capacity(state, self.docs, 'stage')['capacity_ready'])


if __name__ == '__main__':
    unittest.main()
