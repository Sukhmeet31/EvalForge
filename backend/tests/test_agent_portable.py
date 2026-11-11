from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from evalforge import agent_runner, agent_runs, agent_worker
from evalforge.database import open_database
from evalforge.main import create_app
from evalforge.seed import digest
from test_agent_runs import create_run
from test_runs import run_owner
from test_workflow import OWNER_KEY, login


def closed_bundle(client):
    run = create_run(client)
    assert client.get('/api/agent-runs/' + run['id'] + '/export').status_code == 409
    client.post('/api/agent-runs/' + run['id'] + '/cancel')
    response = client.get('/api/agent-runs/' + run['id'] + '/export')
    assert response.status_code == 200, response.text
    return run, response.json()


def test_agent_archive_round_trip_is_inert_and_idempotent(run_owner, tmp_path, monkeypatch):
    source, bundle = closed_bundle(run_owner)
    assert bundle['schema_version'] == 'evalforge-agent-1'
    url = f'sqlite:///{tmp_path / "restored-agent.db"}'
    with TestClient(create_app(url, OWNER_KEY)) as other:
        login(other, OWNER_KEY)
        result = other.post('/api/agent-import', json=bundle)
        assert result.status_code == 200, result.text
        restored = result.json()
        assert restored['id'] != source['id'] and restored['imported'] is True
        assert restored['snapshot'] == source['snapshot']
        assert restored['status'] == 'archived' and len(restored['trials']) == 4
        assert other.post('/api/agent-import', json=bundle).json()['id'] == restored['id']
        assert other.post('/api/agent-runs/' + restored['id'] + '/retry/' + restored['trials'][0]['id']).status_code == 409
        monkeypatch.setattr(agent_runner, 'capabilities', lambda: {'available': True})
        assert agent_worker.work_once(open_database(url)) is False


@pytest.mark.parametrize('mutation', ['checksum', 'created_at', 'active', 'lineage', 'verification', 'path', 'trace', 'snapshot'])
def test_invalid_agent_archives_fail_atomically(run_owner, mutation):
    _, bundle = closed_bundle(run_owner)
    changed = deepcopy(bundle)
    if mutation == 'checksum': changed['checksum'] = '0' * 64
    if mutation == 'created_at': changed['run'].pop('created_at')
    if mutation == 'active': changed['trials'][0]['status'] = 'running'
    if mutation == 'lineage': changed['trials'][0]['data']['previous_attempt_id'] = 'missing'
    if mutation == 'verification': changed['trials'][0]['data']['verification'] = {'passed': True, 'checks': {'x': True}, 'version': 'fake'}
    if mutation == 'path': changed['trials'][0]['data']['artifacts'] = [{'name': '../owner-key', 'sha256': 'a' * 64, 'size': 10, 'media_type': 'application/json', 'available': False}]
    if mutation == 'trace': changed['trials'][0]['data']['trace'] = [{'step': 1, 'action': {'type': 'evaluate', 'script': '1'}, 'observation': {'text': 'ok', 'exit_code': 0, 'truncated': False}}]
    if mutation == 'snapshot': changed['run']['snapshot']['tasks'][0]['instruction'] += ' Changed.'
    if mutation != 'checksum': changed['checksum'] = digest({k: v for k, v in changed.items() if k != 'checksum'})
    before = run_owner.get('/api/agent-runs').json()
    response = run_owner.post('/api/agent-import', json=changed)
    assert response.status_code == 422, response.text
    assert run_owner.get('/api/agent-runs').json() == before
