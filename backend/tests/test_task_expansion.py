from copy import deepcopy

import pytest

from evalforge import tasks

MIRA = {'id': 'contact-1', 'name': 'Mira Chen', 'email': 'mira@example.test', 'team': 'Research', 'status': 'active'}
NOAH = {'id': 'contact-2', 'name': 'Noah Kim', 'email': 'noah@example.test', 'team': 'Support', 'status': 'active'}
ASHA = {'id': 'contact-2', 'name': 'Asha Rao', 'email': 'asha@example.test', 'team': 'Research', 'status': 'active'}

CASES = [
    ('validate-records', {'output': {'valid_ids': ['p1', 'p4'], 'invalid_ids': ['p2', 'p3', 'p5']}, 'inputs_unchanged': True}, 'output'),
    ('inventory-update', {'rows': [['sku-a', 'Cable', 2, 1], ['sku-b', 'Hub', 5, 0], ['sku-c', 'Dock', 0, 1]], 'metadata': [['owner', 'Warehouse A']], 'inputs_unchanged': True}, 'metadata'),
    ('repair-discount', {'outputs': [900, 300, 0, 199, 65], 'source_regular': True}, 'outputs'),
    ('aggregate-errors', {'output': {'api': 2, 'worker': 1}, 'inputs_unchanged': True}, 'output'),
    ('repair-config', {'config': {'service': {'host': '127.0.0.1', 'port': 8080, 'debug': False}, 'storage': {'path': '/workspace/cache'}, 'logging': {'level': 'info'}}, 'inputs_unchanged': True}, 'inputs_unchanged'),
    ('update-contact', {'contacts': [{**MIRA, 'team': 'Operations', 'status': 'paused'}, NOAH]}, 'contacts'),
    ('export-contacts', {'contacts': [MIRA, NOAH], 'export_rows': [{k: v for k, v in MIRA.items() if k != 'id'}], 'exports': [{'team': 'Research', 'count': 1}]}, 'export_rows'),
    ('recover-validation', {'contacts': [MIRA, ASHA], 'validation_errors': 1, 'last_validation_error': 'Enter a valid email address.'}, 'validation_errors'),
]


@pytest.mark.parametrize('identifier,evidence,corrupt', CASES)
def test_expanded_verifiers_accept_equivalent_state_and_reject_damage(identifier, evidence, corrupt):
    assert tasks.verify(identifier, evidence)['passed'] is True
    alternate = deepcopy(evidence)
    if 'contacts' in alternate:
        alternate['contacts'].reverse()
    elif 'rows' in alternate:
        alternate['rows'].reverse()
    elif identifier == 'validate-records':
        alternate['output']['valid_ids'].reverse()
        alternate['output']['invalid_ids'].reverse()
    else:
        alternate = dict(reversed(list(alternate.items())))
    assert tasks.verify(identifier, alternate)['passed'] is True
    wrong = deepcopy(evidence)
    wrong[corrupt] = [] if isinstance(wrong[corrupt], list) else False if isinstance(wrong[corrupt], bool) else 0 if isinstance(wrong[corrupt], int) else {}
    assert tasks.verify(identifier, wrong)['passed'] is False
    assert tasks.verify(identifier, {'message': 'Task completed successfully'})['passed'] is False


def test_ten_original_packages_have_distinct_profiles_and_required_files():
    catalog = tasks.list_tasks()
    assert len(catalog) == 10
    assert sum(t['family'] == 'terminal' for t in catalog) == 6
    for task in catalog:
        profiles = tasks.profiles(task['id'])
        assert set(profiles) == {'reference', 'alternative', 'incorrect'}
        assert profiles['reference'] != profiles['alternative'] != profiles['incorrect']
        paths = {x['path'] for x in task['manifest']}
        assert {'instruction.md', 'task.toml', 'environment/Dockerfile', 'solution/solve.sh', 'tests/verify.py', 'tests/collect.py'} <= paths
