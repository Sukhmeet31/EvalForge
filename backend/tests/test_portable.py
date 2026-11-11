import json
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from evalforge.database import open_database
from evalforge.main import create_app
from evalforge.seed import digest
from evalforge.worker import work_once
from test_experiment_reviews import completed, open_review
from test_runs import run_owner
from test_workflow import OWNER_KEY, form, login


def exported(client):
    experiment = completed(client)
    identifier = experiment['id']
    open_review(client, identifier)
    with TestClient(create_app(client.database_url, OWNER_KEY)) as reviewer:
        key = client.get(f'/api/workspace?experiment_id={identifier}').json()['reviewer_key']
        login(reviewer, key)
        assignment = reviewer.get('/api/assignments').json()['items'][0]
        item = reviewer.get(f"/api/assignments/{assignment['id']}").json()
        reviewer.post(f"/api/assignments/{item['id']}/submit", json=form(item))
    client.post(f'/api/finalize?experiment_id={identifier}', json={'abandon_pending': True})
    response = client.get(f'/api/export?experiment_id={identifier}')
    assert response.status_code == 200, response.text
    return response.json()


def test_portable_round_trip_preserves_evidence_and_never_executes(run_owner, tmp_path):
    bundle = exported(run_owner)
    assert bundle['schema_version'] == 'evalforge-conversations-2'
    assert 'reviewer_key' not in json.dumps(bundle)
    assert 'owner_key' not in json.dumps(bundle)
    target_url = f'sqlite:///{tmp_path / "restore.db"}'
    with TestClient(create_app(target_url, OWNER_KEY)) as target:
        login(target, OWNER_KEY)
        response = target.post('/api/import', json=bundle)
        assert response.status_code == 200, response.text
        imported = response.json()
        assert imported['id'] != bundle['source_id']
        assert imported['imported'] is True
        assert imported['source_id'] == bundle['source_id']
        assert imported['snapshot'] == bundle['experiment']['snapshot']
        assert target.get(f"/api/report?experiment_id={imported['id']}").json()['submitted'] == 1
        assert target.post('/api/import', json=bundle).json()['id'] == imported['id']
        engine = open_database(target_url)
        assert work_once(engine, allow_live=False) is False
        engine.dispose()
        assert target.post(f"/api/experiments/{imported['id']}/retry/{imported['trials'][0]['id']}").status_code == 409


@pytest.mark.parametrize('mutation', ['checksum', 'reference', 'evidence', 'secret', 'active'])
def test_corrupted_or_unsafe_bundle_is_rejected_atomically(run_owner, mutation):
    bundle = exported(run_owner)
    if mutation == 'checksum':
        bundle['experiment']['snapshot']['cases'][0]['prompt'] = 'Tampered'
    elif mutation == 'reference':
        bundle['assignments'][0]['case_data']['trial_ids'][0] = 'unknown-trial'
    elif mutation == 'evidence':
        bundle['assignments'][0]['review']['evidence'][0]['quote'] = 'Wrong quote'
    elif mutation == 'secret':
        bundle['experiment']['api_key'] = 'should-never-be-persisted'
    else:
        bundle['trials'][0]['status'] = 'running'
    if mutation != 'checksum':
        bundle['content_hash'] = digest({k: v for k, v in bundle.items() if k != 'content_hash'})
    response = run_owner.post('/api/import', json=bundle)
    assert response.status_code == 422, response.text
    assert len(run_owner.get('/api/experiments').json()['items']) == 1


def test_conflicting_source_import_is_rejected(run_owner):
    bundle = exported(run_owner)
    assert run_owner.post('/api/import', json=bundle).status_code == 200
    other = deepcopy(bundle)
    other['experiment']['title'] = 'Another title'
    other['content_hash'] = digest({k: v for k, v in other.items() if k != 'content_hash'})
    assert run_owner.post('/api/import', json=other).status_code == 409


@pytest.mark.parametrize('field', ['created_at', 'dataset_version', 'rubric_hash', 'reviewer', 'finalized_at'])
def test_missing_required_experiment_fields_cannot_poison_history(run_owner, field):
    bundle = exported(run_owner)
    del bundle['experiment'][field]
    bundle['content_hash'] = digest({k: v for k, v in bundle.items() if k != 'content_hash'})
    assert run_owner.post('/api/import', json=bundle).status_code == 422
    history = run_owner.get('/api/experiments')
    assert history.status_code == 200
    assert len(history.json()['items']) == 1


@pytest.mark.parametrize('mutation', ['created_at_object', 'error_object', 'latency_nan', 'submitted_at_object', 'config_source_object'])
def test_malformed_record_types_do_not_reach_the_workbench(run_owner, mutation):
    bundle = exported(run_owner)
    if mutation == 'created_at_object':
        bundle['experiment']['created_at'] = {'bad': 'date'}
    elif mutation == 'error_object':
        bundle['trials'][0]['data']['error_message'] = {'bad': 'message'}
    elif mutation == 'latency_nan':
        bundle['trials'][0]['data']['latency_ms'] = 'not-a-number'
    elif mutation == 'submitted_at_object':
        bundle['assignments'][0]['submitted_at'] = {'bad': 'date'}
    else:
        bundle['experiment']['snapshot']['configurations'][0]['source'] = {'bad': 'source'}
        bundle['experiment']['configurations'] = deepcopy(bundle['experiment']['snapshot']['configurations'])
        bundle['experiment']['snapshot_hash'] = digest(bundle['experiment']['snapshot'])
    bundle['content_hash'] = digest({k: v for k, v in bundle.items() if k != 'content_hash'})
    assert run_owner.post('/api/import', json=bundle).status_code == 422
