import importlib
import importlib.util
import time
import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select, update

from evalforge.database import experiments, open_database, transaction, trials
from test_runs import create, creation, run_owner


def worker_module():
    assert importlib.util.find_spec('evalforge.worker') is not None, 'Worker is missing'
    return importlib.import_module('evalforge.worker')


def detail(client, identifier):
    return client.get(f'/api/experiments/{identifier}').json()


def test_separate_worker_completes_fixture_attempts_and_retains_provenance(run_owner):
    worker = worker_module()
    experiment = create(run_owner)
    engine = open_database(run_owner.database_url)
    for _ in range(4):
        assert worker.work_once(engine) is True
    assert worker.work_once(engine) is False
    saved = detail(run_owner, experiment['id'])
    assert saved['counts'] == {'succeeded': 4}
    assert saved['provenance'] == 'authored_fixtures'
    for item in saved['trials']:
        assert item['data']['output']
        assert len(item['data']['output_hash']) == 64
        assert item['data']['usage'] is None
        assert item['data']['cost_usd'] is None
        assert item['data']['latency_ms'] >= 0
    engine.dispose()


def test_live_worker_requires_opt_in_and_local_model_before_claim(run_owner, monkeypatch):
    worker = worker_module()
    body = creation(run_owner)
    for config in body['configurations']:
        config.update(provider='ollama', model='chosen-model:latest', model_digest='a' * 64)
    body['confirm_live'] = True
    experiment = run_owner.post('/api/experiments', json=body).json()
    engine = open_database(run_owner.database_url)
    monkeypatch.setattr(worker.providers, 'local_inventory', lambda: {'available': False, 'models': [], 'message': 'Ollama is unavailable.'})
    assert worker.work_once(engine) is False
    assert worker.work_once(engine, allow_live=True) is False
    assert detail(run_owner, experiment['id'])['counts'] == {'queued': 4}
    engine.dispose()


def test_atomic_claim_expired_lease_and_explicit_retry(run_owner):
    worker = worker_module()
    experiment = create(run_owner)
    engine = open_database(run_owner.database_url)
    with ThreadPoolExecutor(max_workers=2) as pool:
        claims = list(pool.map(lambda _: worker.claim_next(engine, False), range(2)))
    assert len([x for x in claims if x]) == 1
    claim = next(x for x in claims if x)
    with transaction(engine) as connection:
        connection.execute(update(trials).where(trials.c.id == claim['id']).values(lease_until=time.time() - 1))
    worker.recover_expired(engine)
    saved = detail(run_owner, experiment['id'])
    interrupted = next(t for t in saved['trials'] if t['id'] == claim['id'])
    assert interrupted['status'] == 'interrupted'
    assert interrupted['data']['possibly_incurred_usage'] is True
    response = run_owner.post(f"/api/experiments/{experiment['id']}/retry/{claim['id']}")
    assert response.status_code == 200, response.text
    saved = detail(run_owner, experiment['id'])
    retry = next(t for t in saved['trials'] if t['attempt'] == 2)
    assert retry['data']['previous_attempt_id'] == claim['id']
    assert run_owner.post(f"/api/experiments/{experiment['id']}/retry/{claim['id']}").status_code == 409
    engine.dispose()


def test_cancel_stops_future_work_and_preserves_completed_attempts(run_owner):
    worker = worker_module()
    experiment = create(run_owner)
    engine = open_database(run_owner.database_url)
    worker.work_once(engine)
    response = run_owner.post(f"/api/experiments/{experiment['id']}/cancel")
    assert response.status_code == 200, response.text
    assert worker.work_once(engine) is False
    assert detail(run_owner, experiment['id'])['counts'] == {'succeeded': 1, 'cancelled': 3}
    engine.dispose()


def test_deadline_and_total_attempt_limits_are_enforced(run_owner):
    worker = worker_module()
    body = creation(run_owner)
    body['limits']['max_attempts'] = 4
    experiment = run_owner.post('/api/experiments', json=body).json()
    engine = open_database(run_owner.database_url)
    claim = worker.claim_next(engine, False)
    with transaction(engine) as connection:
        connection.execute(update(trials).where(trials.c.id == claim['id']).values(lease_until=time.time() - 1))
        data = connection.execute(select(experiments.c.data).where(experiments.c.id == experiment['id'])).scalar_one()
        connection.execute(update(experiments).where(experiments.c.id == experiment['id']).values(data={**data, 'execution_started_at': time.time() - 301}))
    worker.recover_expired(engine)
    assert run_owner.post(f"/api/experiments/{experiment['id']}/retry/{claim['id']}").status_code == 409
    assert worker.work_once(engine) is False
    assert detail(run_owner, experiment['id'])['counts'] == {'interrupted': 1, 'cancelled': 3}
    engine.dispose()


def test_retry_after_cancel_does_not_revive_cancelled_inflight_attempt(run_owner, monkeypatch):
    worker = worker_module()
    experiment = create(run_owner)
    engine = open_database(run_owner.database_url)
    started, release = threading.Event(), threading.Event()
    original = worker.execute_bounded
    def delayed(claim):
        started.set()
        assert release.wait(5)
        return original(claim)
    monkeypatch.setattr(worker, 'execute_bounded', delayed)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(worker.work_once, engine)
        try:
            assert started.wait(5)
            run_owner.post(f"/api/experiments/{experiment['id']}/cancel")
            saved = detail(run_owner, experiment['id'])
            running = next(item for item in saved['trials'] if item['status'] == 'running')
            sibling = next(item for item in saved['trials'] if item['status'] == 'cancelled')
            assert run_owner.post(f"/api/experiments/{experiment['id']}/retry/{sibling['id']}").status_code == 200
        finally:
            release.set()
        assert future.result(timeout=5)
    saved = detail(run_owner, experiment['id'])
    assert next(item for item in saved['trials'] if item['id'] == running['id'])['status'] == 'cancelled'
    assert next(item for item in saved['trials'] if item['attempt'] == 2)['status'] == 'queued'
    engine.dispose()
