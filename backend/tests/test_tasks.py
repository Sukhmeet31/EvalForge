from copy import deepcopy

import pytest
from fastapi import HTTPException

from evalforge import tasks


def test_task_catalog_freezes_packages_without_exposing_solution_actions(tmp_path, monkeypatch):
    catalog = tasks.list_tasks()
    assert {'paid-orders', 'create-contact'} <= {t['id'] for t in catalog}
    assert {t['family'] for t in catalog} == {'terminal', 'browser'}
    task = tasks.get_task('paid-orders')
    assert len(task['hash']) == 64 and task['hash'] == tasks.get_task('paid-orders')['hash']
    assert 'actions' not in task and 'solution' not in task['instruction'].lower()
    assert all(name in tasks.profiles('paid-orders') for name in ('reference', 'alternative', 'incorrect'))
    import shutil
    shutil.copytree(tasks.TASK_ROOT, tmp_path / 'tasks')
    monkeypatch.setattr(tasks, 'TASK_ROOT', tmp_path / 'tasks')
    instruction = tmp_path / 'tasks' / 'paid-orders' / 'instruction.md'
    instruction.write_text(instruction.read_text() + '\nPreserve input files.\n')
    assert tasks.get_task('paid-orders')['hash'] != task['hash']


@pytest.mark.parametrize('identifier', ['../paid-orders', '/tmp/a', 'paid-orders/solution', 'unknown'])
def test_only_allowlisted_task_identifiers_resolve(identifier):
    with pytest.raises(HTTPException) as error:
        tasks.get_task(identifier)
    assert error.value.status_code == 404


@pytest.mark.parametrize('candidate', [
    {'currency': 'USD', 'paid_total_cents': 3450, 'paid_order_ids': ['o-101', 'o-104']},
    {'paid_order_ids': ['o-104', 'o-101'], 'paid_total_cents': 3450, 'currency': 'USD'},
])
def test_paid_orders_verifies_meaning_independent_of_json_order(candidate):
    result = tasks.verify('paid-orders', {'output': candidate, 'inputs_unchanged': True})
    assert result['passed'] is True
    assert result['checks'] and all(result['checks'].values())


@pytest.mark.parametrize('candidate', [
    {'output': {'currency': 'USD', 'paid_total_cents': 4450, 'paid_order_ids': ['o-101', 'o-102', 'o-104']}, 'inputs_unchanged': True},
    {'output': {'currency': 'USD', 'paid_total_cents': 3450, 'paid_order_ids': ['o-101', 'o-104']}, 'inputs_unchanged': False},
    {'output': 'Done successfully!', 'inputs_unchanged': True},
    {'output': None, 'inputs_unchanged': True},
])
def test_paid_orders_rejects_wrong_state_and_completion_claims(candidate):
    assert tasks.verify('paid-orders', candidate)['passed'] is False


def test_browser_creation_checks_persisted_state_and_preserves_other_records():
    existing = {'id': 'contact-1', 'name': 'Mira Chen', 'email': 'mira@example.test', 'team': 'Research', 'status': 'active'}
    new = {'id': 'contact-2', 'name': 'Asha Rao', 'email': 'asha@example.test', 'team': 'Research', 'status': 'active'}
    good = {'contacts': [existing, new]}
    assert tasks.verify('create-contact', good)['passed'] is True
    reordered = {'contacts': [new, existing]}
    assert tasks.verify('create-contact', reordered)['passed'] is True
    wrong = deepcopy(good)
    wrong['contacts'][1]['email'] = 'asha@wrong.test'
    assert tasks.verify('create-contact', wrong)['passed'] is False
    assert tasks.verify('create-contact', {'contacts': [new]})['passed'] is False
    assert tasks.verify('create-contact', {'contacts': [existing]})['passed'] is False
