from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from evalforge.main import create_app
from test_workflow import OWNER_KEY, login
from test_runs import run_owner


def request_body():
    return {'title': 'Original task check', 'task_ids': ['paid-orders', 'create-contact'], 'repetitions': 1,
            'configurations': [{'id': 'reference-agent', 'name': 'Reference script', 'provider': 'scripted', 'model': 'reference'},
                               {'id': 'wrong-agent', 'name': 'Plausible wrong script', 'provider': 'scripted', 'model': 'incorrect'}],
            'limits': {'max_attempts': 12, 'max_steps': 20, 'tool_timeout_seconds': 10, 'agent_timeout_seconds': 120, 'max_elapsed_seconds': 1800},
            'request_id': 'agent-request-1', 'confirm_live': False}


def create_run(client):
    response = client.post('/api/agent-runs', json=request_body())
    assert response.status_code == 200, response.text
    return response.json()


def test_agent_run_snapshots_are_durable_idempotent_and_separate_from_conversations(run_owner):
    catalog = run_owner.get('/api/tasks')
    assert catalog.status_code == 200
    assert {'paid-orders', 'create-contact'} <= {x['id'] for x in catalog.json()['items']}
    created = create_run(run_owner)
    assert len(created['trials']) == 4
    assert created['provenance'] == 'scripted'
    assert created['metrics']['valid_verifications'] == 0
    assert created['metrics']['scheduled_slots'] == 4
    assert len(created['snapshot_hash']) == 64
    assert create_run(run_owner)['id'] == created['id']
    changed = request_body()
    changed['title'] = 'Changed payload'
    assert run_owner.post('/api/agent-runs', json=changed).status_code == 409
    assert run_owner.get('/api/experiments').json()['items'] == []
    assert run_owner.get('/api/workspace').json()['total'] == 10
    with TestClient(create_app(run_owner.database_url, OWNER_KEY)) as restarted:
        login(restarted, OWNER_KEY)
        restored = restarted.get('/api/agent-runs/' + created['id']).json()
        assert restored['snapshot'] == created['snapshot']
        assert [t['id'] for t in restored['trials']] == [t['id'] for t in created['trials']]


@pytest.mark.parametrize('mutation', ['path', 'duplicates', 'budget', 'cloud', 'missing_opt_in', 'too_many_steps'])
def test_invalid_agent_requests_never_queue_execution(run_owner, mutation):
    body = request_body()
    if mutation == 'path': body['task_ids'] = ['../paid-orders']
    if mutation == 'duplicates': body['task_ids'] = ['paid-orders', 'paid-orders']
    if mutation == 'budget': body['limits']['max_attempts'] = 1
    if mutation in {'cloud', 'missing_opt_in'}:
        for config in body['configurations']:
            config.update(provider='ollama', model='kimi:cloud' if mutation == 'cloud' else 'local:latest', model_digest='a' * 64)
    if mutation == 'too_many_steps': body['limits']['max_steps'] = 41
    assert run_owner.post('/api/agent-runs', json=body).status_code in {404, 422}
    assert run_owner.get('/api/agent-runs').json()['items'] == []


def test_reviewer_cannot_inspect_create_or_import_agent_records(run_owner):
    run = create_run(run_owner)
    key = run_owner.get('/api/workspace').json()['reviewer_key']
    login(run_owner, key)
    for path in ['/api/tasks', '/api/agent-capabilities', '/api/agent-runs', '/api/agent-runs/' + run['id']]:
        assert run_owner.get(path).status_code == 403
    assert run_owner.post('/api/agent-runs', json=request_body()).status_code == 403
    assert run_owner.post('/api/agent-import', json={}).status_code == 403


def test_agent_cancel_and_retry_preserve_prior_attempts_and_budget(run_owner):
    run = create_run(run_owner)
    root = '/api/agent-runs/' + run['id']
    cancelled = run_owner.post(root + '/cancel').json()
    assert all(t['status'] == 'cancelled' for t in cancelled['trials'])
    first = cancelled['trials'][0]
    retried = run_owner.post(root + '/retry/' + first['id'])
    assert retried.status_code == 200, retried.text
    latest = retried.json()
    assert len(latest['trials']) == 5
    added = next(t for t in latest['trials'] if t['status'] == 'queued')
    assert added['data']['previous_attempt_id'] == first['id']
    assert next(t for t in latest['trials'] if t['id'] == first['id'])['status'] == 'cancelled'
    assert run_owner.post(root + '/retry/' + first['id']).status_code == 409


def test_artifact_delivery_checks_membership_hash_and_fixed_names(run_owner):
    from sqlalchemy import update
    from evalforge import agent_runner, agent_runs
    from evalforge.database import open_database, transaction, agent_trials
    run = create_run(run_owner)
    trial = run['trials'][0]
    engine = open_database(run_owner.database_url)
    directory = agent_runs.artifact_directory(engine, trial['id'])
    directory.mkdir(parents=True)
    (directory / 'outcome.json').write_text('{"saved":true}', encoding='utf-8')
    artifact = agent_runner.read_artifact(directory, 'outcome.json', 65536)
    with transaction(engine) as connection:
        connection.execute(update(agent_trials).where(agent_trials.c.id == trial['id']).values(data={**trial['data'], 'artifacts': [artifact]}))
    url = '/api/agent-runs/' + run['id'] + '/artifacts/' + trial['id'] + '/outcome.json'
    response = run_owner.get(url)
    assert response.status_code == 200 and response.json() == {'saved': True}
    assert 'attachment' in response.headers['content-disposition']
    assert run_owner.get(url.replace(run['id'], 'unknown')).status_code == 404
    assert run_owner.get(url.replace('outcome.json', 'claim.json')).status_code == 404
    (directory / 'outcome.json').write_text('{"saved":false}', encoding='utf-8')
    assert run_owner.get(url).status_code in {404, 409}
