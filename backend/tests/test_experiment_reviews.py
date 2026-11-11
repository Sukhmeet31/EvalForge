import json

from fastapi.testclient import TestClient

from evalforge.database import open_database
from evalforge.main import create_app
from evalforge.worker import work_once
from test_runs import create, creation, run_owner
from test_workflow import OWNER_KEY, form, login


def completed(client, count=2, repetitions=1, request_id='test-experiment-request'):
    body = creation(client, count=count, repetitions=repetitions)
    body['request_id'] = request_id
    response = client.post('/api/experiments', json=body)
    assert response.status_code == 200, response.text
    experiment = response.json()
    engine = open_database(client.database_url)
    while work_once(engine):
        pass
    engine.dispose()
    return experiment


def open_review(client, identifier):
    response = client.post(f'/api/experiments/{identifier}/open-review')
    assert response.status_code == 200, response.text
    return response.json()


def test_completed_outputs_form_stable_pairs_and_reviewer_is_scoped(run_owner):
    experiment = completed(run_owner, repetitions=2)
    opened = open_review(run_owner, experiment['id'])
    assert opened['pair_count'] == 4
    assert opened['missing_pairs'] == 0
    assert open_review(run_owner, experiment['id'])['pair_count'] == 4
    pilot_key = run_owner.get('/api/workspace').json()['reviewer_key']
    key = run_owner.get(f"/api/workspace?experiment_id={experiment['id']}").json()['reviewer_key']
    assert key != pilot_key
    with TestClient(create_app(run_owner.database_url, OWNER_KEY)) as reviewer:
        login(reviewer, key)
        items = reviewer.get('/api/assignments').json()['items']
        assert len(items) == 4
        item = reviewer.get(f"/api/assignments/{items[0]['id']}").json()
        for forbidden in ['model_digest', 'config-one', 'config-two', 'provider', 'snapshot', 'reference', 'model_details']:
            assert forbidden not in json.dumps(item)
        assert reviewer.post(f"/api/assignments/{item['id']}/submit", json=form(item)).status_code == 200
        login(reviewer, pilot_key)
        assert reviewer.get(f"/api/assignments/{item['id']}").status_code == 404
        assert reviewer.put(f"/api/assignments/{item['id']}/draft", json={'data': {}}).status_code == 404
        assert reviewer.post(f"/api/assignments/{item['id']}/submit", json=form(item)).status_code == 404
    assert run_owner.get(f"/api/workspace?experiment_id={experiment['id']}").json()['submitted'] == 1
    assert run_owner.get('/api/workspace').json()['submitted'] == 0


def test_missing_candidate_is_excluded_and_execution_is_sealed(run_owner):
    experiment = create(run_owner)
    engine = open_database(run_owner.database_url)
    assert work_once(engine)
    assert run_owner.post(f"/api/experiments/{experiment['id']}/open-review").status_code == 409
    run_owner.post(f"/api/experiments/{experiment['id']}/cancel")
    opened = open_review(run_owner, experiment['id'])
    assert opened['pair_count'] == 0
    assert opened['missing_pairs'] == 2
    attempt = run_owner.get(f"/api/experiments/{experiment['id']}").json()['trials'][0]
    assert run_owner.post(f"/api/experiments/{experiment['id']}/retry/{attempt['id']}").status_code == 409
    assert work_once(engine) is False
    engine.dispose()


def test_scoped_finalize_report_and_export_do_not_change_pilot(run_owner):
    experiment = completed(run_owner)
    open_review(run_owner, experiment['id'])
    query = f"?experiment_id={experiment['id']}"
    assert run_owner.post('/api/finalize' + query, json={'abandon_pending': True}).status_code == 200
    report = run_owner.get('/api/report' + query).json()
    assert report['total'] == 2 and report['submitted'] == 0
    assert report['missing_pairs'] == 0
    assert report['scheduled_pairs'] == 2
    assert run_owner.get('/api/workspace').json()['status'] == 'open'
    bundle = run_owner.get('/api/export' + query).json()
    assert bundle['schema_version'] == 'evalforge-conversations-2'
    assert len(bundle['trials']) == 4
