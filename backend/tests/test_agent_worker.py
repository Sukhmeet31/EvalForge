import time
from copy import deepcopy

from sqlalchemy import select, update

from evalforge import agent_runner, agent_runs, agent_worker, worker
from evalforge.database import agent_trials, open_database, transaction
from test_agent_runs import create_run, request_body
from test_runs import run_owner, create as create_conversation


def completed(passed=True):
    return {'status': 'succeeded', 'verification': {'passed': passed, 'checks': {'outcome': passed}, 'version': 'test-1'},
            'trace': [{'step': 1, 'action': {'type': 'observe'}, 'observation': {'text': 'Saved', 'exit_code': 0, 'truncated': False, 'elapsed_ms': 10.0}}],
            'artifacts': [], 'runtime': {'harbor': '0.25.0', 'platform': 'Linux', 'harness': 'evalforge-agent-1', 'python': '3.13.17', 'isolation': None},
            'usage': None, 'cost_usd': None, 'error_category': None, 'error_message': None, 'provenance': 'scripted'}


def test_unavailable_worker_does_not_claim_or_simulate_a_trial(run_owner, monkeypatch):
    run = create_run(run_owner)
    engine = open_database(run_owner.database_url)
    monkeypatch.setattr(agent_runner, 'capabilities', lambda: {'available': False})
    assert agent_worker.work_once(engine) is False
    assert agent_runs.get_run(engine, run['id'])['counts'] == {'queued': 4}


def test_worker_keeps_verifier_failure_separate_from_infrastructure_failure(run_owner, monkeypatch):
    run = create_run(run_owner)
    engine = open_database(run_owner.database_url)
    monkeypatch.setattr(agent_runner, 'capabilities', lambda: {'available': True})
    monkeypatch.setattr(agent_runner, 'execute_attempt', lambda claim, directory, cancelled: completed(False))
    assert agent_worker.work_once(engine) is True
    state = agent_runs.get_run(engine, run['id'])
    assert state['counts'] == {'succeeded': 1, 'queued': 3}
    assert state['metrics']['valid_verifications'] == 1 and state['metrics']['failed'] == 1
    monkeypatch.setattr(agent_runner, 'execute_attempt', lambda *args: agent_runner.failure('environment_unavailable'))
    assert agent_worker.work_once(engine) is True
    state = agent_runs.get_run(engine, run['id'])
    assert state['metrics']['valid_verifications'] == 1 and state['counts']['infrastructure_error'] == 1


def test_worker_claim_is_global_across_conversation_and_agent_jobs(run_owner, monkeypatch):
    create_run(run_owner)
    create_conversation(run_owner)
    engine = open_database(run_owner.database_url)
    monkeypatch.setattr(agent_runner, 'capabilities', lambda: {'available': True})
    claim = agent_worker.claim_next(engine)
    assert claim is not None
    assert agent_worker.claim_next(engine) is None
    assert worker.claim_next(engine) is None


def test_expired_agent_claim_is_interrupted_and_retry_keeps_lineage(run_owner, monkeypatch):
    run = create_run(run_owner)
    engine = open_database(run_owner.database_url)
    monkeypatch.setattr(agent_runner, 'capabilities', lambda: {'available': True})
    claim = agent_worker.claim_next(engine)
    with transaction(engine) as connection:
        connection.execute(update(agent_trials).where(agent_trials.c.id == claim['id']).values(lease_until=time.time() - 10))
    agent_worker.recover_expired(engine)
    state = agent_runs.get_run(engine, run['id'])
    old = next(x for x in state['trials'] if x['id'] == claim['id'])
    assert old['status'] == 'interrupted' and old['data']['verification'] is None
    retried = agent_runs.retry(engine, run['id'], claim['id'])
    assert any(x['data']['previous_attempt_id'] == claim['id'] for x in retried['trials'])


def test_cancel_flag_survives_sibling_retry_and_discards_verifier_score(run_owner, monkeypatch):
    run = create_run(run_owner)
    engine = open_database(run_owner.database_url)
    monkeypatch.setattr(agent_runner, 'capabilities', lambda: {'available': True})
    def execute(claim, directory, cancelled):
        state = agent_runs.cancel(engine, run['id'])
        sibling = next(t for t in state['trials'] if t['id'] != claim['id'])
        agent_runs.retry(engine, run['id'], sibling['id'])
        assert cancelled() is True
        return completed(True)
    monkeypatch.setattr(agent_runner, 'execute_attempt', execute)
    assert agent_worker.work_once(engine)
    state = agent_runs.get_run(engine, run['id'])
    assert state['counts']['cancelled'] == 4 and state['counts']['queued'] == 1
    assert state['metrics']['valid_verifications'] == 0


def test_live_agent_needs_worker_opt_in_and_exact_model_inventory(run_owner, monkeypatch):
    body = request_body()
    body['confirm_live'] = True
    for config in body['configurations']:
        config.update(provider='ollama', model='local:latest', model_digest='a' * 64)
    response = run_owner.post('/api/agent-runs', json=body)
    assert response.status_code == 200
    engine = open_database(run_owner.database_url)
    monkeypatch.setattr(agent_runner, 'capabilities', lambda: {'available': True})
    assert agent_worker.claim_next(engine) is None
    monkeypatch.setattr(agent_worker.providers, 'local_inventory', lambda: {'available': True, 'models': []})
    assert agent_worker.claim_next(engine, allow_live=True) is None
