import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from evalforge.main import create_app
from test_workflow import OWNER_KEY, login
from evalforge.seed import RUBRIC


def test_simultaneous_first_start_preserves_one_schema_and_one_pilot(tmp_path):
    barrier = threading.Barrier(4)
    url = f'sqlite:///{tmp_path / "simultaneous.db"}'
    def start(_):
        barrier.wait(timeout=5)
        with TestClient(create_app(url, OWNER_KEY)) as client:
            login(client, OWNER_KEY)
            return client.get('/api/workspace').json()['total']
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(start, range(4))) == [10, 10, 10, 10]


@pytest.fixture
def run_owner(tmp_path):
    url = f'sqlite:///{tmp_path / "runs.db"}'
    with TestClient(create_app(url, OWNER_KEY)) as client:
        login(client, OWNER_KEY)
        client.database_url = url
        yield client


def creation(client, repetitions=1, count=2):
    response = client.get('/api/catalog')
    assert response.status_code == 200, response.text
    catalog = response.json()
    dataset = next(x for x in catalog['items'] if x['kind'] == 'dataset')
    rubric = next(x for x in catalog['items'] if x['kind'] == 'rubric')
    return {
        'title': 'A reproducible comparison', 'dataset_id': dataset['id'], 'rubric_id': rubric['id'],
        'case_ids': [x['id'] for x in dataset['data']['cases'][:count]],
        'configurations': [
            {'id': 'config-one', 'name': 'Careful', 'provider': 'fixture', 'model': 'precise', 'instructions': 'Be accurate.'},
            {'id': 'config-two', 'name': 'Brief', 'provider': 'fixture', 'model': 'flawed', 'instructions': 'Be brief.'},
        ],
        'repetitions': repetitions,
        'limits': {'max_attempts': 20, 'max_output_tokens': 128, 'request_timeout_seconds': 10, 'max_elapsed_seconds': 300},
        'request_id': 'test-experiment-request', 'confirm_live': False,
    }


def create(client, **kwargs):
    response = client.post('/api/experiments', json=creation(client, **kwargs))
    assert response.status_code == 200, response.text
    return response.json()


def test_catalog_is_immutable_and_contains_inputs_without_fixture_answers(run_owner):
    response = run_owner.get('/api/catalog')
    assert response.status_code == 200
    dataset = next(x for x in response.json()['items'] if x['kind'] == 'dataset' and x['data']['name'] == 'Everyday reasoning')
    assert len(dataset['data']['cases']) == 10
    assert 'responses' not in dataset['data']['cases'][0]
    changed = deepcopy(dataset['data'])
    changed['version'] = '1.1'
    changed['cases'][0]['prompt'] = 'A different prompt.'
    new = run_owner.post('/api/catalog', json={'kind': 'dataset', 'data': changed})
    assert new.status_code == 200, new.text
    assert new.json()['id'] != dataset['id']
    assert new.json()['hash'] != dataset['hash']
    old = next(x for x in run_owner.get('/api/catalog').json()['items'] if x['id'] == dataset['id'])
    assert old == dataset
    assert run_owner.post('/api/catalog', json={'kind': 'dataset', 'data': changed}).json()['id'] == new.json()['id']


def test_experiment_snapshots_counts_idempotency_and_restart(run_owner):
    response = run_owner.post('/api/experiments', json=creation(run_owner, repetitions=2))
    assert response.status_code == 200, response.text
    experiment = response.json()
    assert experiment['status'] == 'preparing'
    assert len(experiment['trials']) == 8
    assert all(t['status'] == 'queued' and t['attempt'] == 1 for t in experiment['trials'])
    assert experiment['snapshot']['limits']['max_output_tokens'] == 128
    assert experiment['snapshot']['environment']['python']
    assert len(experiment['snapshot']['configurations'][0]['hash']) == 64
    assert run_owner.post('/api/experiments', json=creation(run_owner, repetitions=2)).json()['id'] == experiment['id']
    conflicting = creation(run_owner, repetitions=2)
    conflicting['title'] = 'Changed'
    assert run_owner.post('/api/experiments', json=conflicting).status_code == 409
    with TestClient(create_app(run_owner.database_url, OWNER_KEY)) as restarted:
        login(restarted, OWNER_KEY)
        assert restarted.get(f"/api/experiments/{experiment['id']}").json() == experiment
        assert restarted.get('/api/workspace').json()['total'] == 10


@pytest.mark.parametrize('mutation', [
    lambda b: b['configurations'][1].update(id='config-one'),
    lambda b: b['limits'].update(max_attempts=1),
    lambda b: b['limits'].update(max_output_tokens=0),
    lambda b: b.update(case_ids=['missing']),
    lambda b: b.update(repetitions=0),
    lambda b: b['configurations'][0].update(provider='unknown'),
    lambda b: b['configurations'][0].update(provider='ollama', model='user-selected-model'),
])
def test_invalid_experiments_never_queue_work(run_owner, mutation):
    body = creation(run_owner)
    mutation(body)
    assert run_owner.post('/api/experiments', json=body).status_code == 422
    assert run_owner.get('/api/experiments').json()['items'] == []


def test_reviewer_cannot_access_run_records(run_owner):
    key = run_owner.get('/api/workspace').json()['reviewer_key']
    login(run_owner, key)
    for path in ['/api/catalog', '/api/experiments', '/api/experiments/unknown']:
        assert run_owner.get(path).status_code == 403
    assert run_owner.post('/api/experiments', json={}).status_code == 403


def test_old_assignment_schema_migrates_once_without_changing_evidence(tmp_path):
    path = tmp_path / 'old.db'
    url = f'sqlite:///{path}'
    # Create the original milestone-1 table shape, then let normal startup seed it.
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE experiments (id VARCHAR PRIMARY KEY, data JSON NOT NULL)')
        db.execute('INSERT INTO experiments VALUES (?, ?)', ('pilot-01', json.dumps({
            'title': 'Original saved pilot', 'status': 'open', 'dataset_version': '1.0', 'rubric': RUBRIC,
            'reviewer_key': 'original-private-reviewer-key', 'configurations': [], 'provenance': 'authored_fixtures', 'created_at': '2026-11-11T00:00:00Z'})))
        db.execute('CREATE TABLE assignments (id VARCHAR PRIMARY KEY, ordinal INTEGER UNIQUE NOT NULL, case_data JSON NOT NULL, a_key VARCHAR NOT NULL, b_key VARCHAR NOT NULL, status VARCHAR NOT NULL, draft JSON, review JSON, submitted_at VARCHAR, payload_hash VARCHAR, receipt JSON)')
        db.execute('INSERT INTO assignments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            ('legacy-id', 1, json.dumps({'id': 'old-case', 'title': 'Preserved', 'category': 'Legacy', 'prompt': 'Old prompt', 'context': '', 'responses': {'x': 'First', 'y': 'Second'}}), 'x', 'y', 'pending', json.dumps({'rationale': 'Keep my work'}), None, None, None, None))
    for _ in range(2):
        with TestClient(create_app(url, OWNER_KEY)) as client:
            login(client, OWNER_KEY)
            key = client.get('/api/workspace').json()['reviewer_key']
            login(client, key)
            items = client.get('/api/assignments').json()['items']
            assert len([x for x in items if x['id'] == 'legacy-id']) == 1
            item = client.get('/api/assignments/legacy-id').json()
            assert item['draft'] == {'rationale': 'Keep my work'}
            assert item['responses'] == {'A': 'First', 'B': 'Second'}
