"""Separate single-concurrency task worker with durable leases and explicit retries."""
import argparse
import os
import threading
import time
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, update

from . import agent_runner, agent_runs, providers, worker
from .database import agent_runs as studies, agent_trials, open_database, transaction, trials
from .seed import now


def recover_expired(engine):
    with transaction(engine) as connection:
        for item in connection.execute(select(agent_trials).where(agent_trials.c.status == 'running', agent_trials.c.lease_until < time.time())).mappings():
            # Keep the database claim occupied until the old child/container is stopped.
            agent_runner.terminate_child(agent_runs.artifact_directory(engine, item['id']))
            agent_runner.cleanup(item['id'])
            data = agent_runs.get_data(connection, item['run_id'])
            connection.execute(update(agent_trials).where(agent_trials.c.id == item['id']).values(status='interrupted', lease_until=None,
                data={**item['data'], 'finished_at': now(), 'verification': None, 'error_category': 'worker_interrupted',
                      'error_message': 'The worker lease expired. Retry explicitly after inspecting retained evidence.', 'possibly_incurred_usage': data['provenance'] == 'local_ollama'}))


def claim_next(engine, allow_live=False):
    if not agent_runner.capabilities()['available']:
        return None
    recover_expired(engine)
    worker.recover_expired(engine)
    inventory = providers.local_inventory() if allow_live else None
    with transaction(engine) as connection:
        if connection.execute(select(agent_trials.c.id).where(agent_trials.c.status == 'running')).first() or connection.execute(select(trials.c.id).where(trials.c.status == 'running')).first():
            return None
        for item in connection.execute(select(agent_trials).where(agent_trials.c.status == 'queued')).mappings():
            data = agent_runs.get_data(connection, item['run_id'])
            if data.get('imported'):
                continue
            snapshot = data['snapshot']
            started = data['execution_started_at']
            expired = started is not None and time.time() - started >= snapshot['limits']['max_elapsed_seconds']
            if data['cancel_requested'] or expired:
                connection.execute(update(agent_trials).where(agent_trials.c.id == item['id']).values(status='cancelled',
                    data={**item['data'], 'finished_at': now(), 'error_category': 'elapsed_budget' if expired else 'cancelled'}))
                continue
            config = next(c for c in snapshot['configurations'] if c['id'] == item['config_id'])
            if config['provider'] == 'ollama' and (not allow_live or not providers.ready_model(config, inventory)):
                continue
            if started is None:
                started = time.time()
                connection.execute(update(studies).where(studies.c.id == item['run_id']).values(data={**data, 'execution_started_at': started}))
            token = str(uuid4())
            record = {**item['data'], 'started_at': now()}
            connection.execute(update(agent_trials).where(agent_trials.c.id == item['id']).values(status='running', worker_id=token,
                lease_until=time.time() + 15, data=record))
            return {**dict(item), 'worker_id': token, 'data': record, 'config': config,
                    'task': next(t for t in snapshot['tasks'] if t['id'] == item['task_id']), 'limits': snapshot['limits'],
                    'deadline': started + snapshot['limits']['max_elapsed_seconds']}
    return None


def heartbeat(engine, claim, stop):
    while not stop.wait(2):
        try:
            with transaction(engine) as connection:
                connection.execute(update(agent_trials).where(agent_trials.c.id == claim['id'], agent_trials.c.worker_id == claim['worker_id'],
                    agent_trials.c.status == 'running').values(lease_until=time.time() + 15))
        except Exception:
            return


def work_once(engine, allow_live=False):
    claim = claim_next(engine, allow_live)
    if claim is None:
        return False
    stop = threading.Event()
    pulse = threading.Thread(target=heartbeat, args=(engine, claim, stop), daemon=True)
    pulse.start()
    began = time.monotonic()

    def cancelled():
        if time.time() >= claim['deadline']:
            return True
        with engine.connect() as connection:
            item = connection.execute(select(agent_trials).where(agent_trials.c.id == claim['id'])).mappings().one()
            return item['status'] != 'running' or item['worker_id'] != claim['worker_id'] or item['data']['cancel_requested']

    try:
        try:
            result = agent_runner.execute_attempt(claim, agent_runs.artifact_directory(engine, claim['id']), cancelled)
        except Exception:
            agent_runner.cleanup(claim['id'])
            result = agent_runner.failure('runner_error')
        with transaction(engine) as connection:
            item = connection.execute(select(agent_trials).where(agent_trials.c.id == claim['id'])).mappings().one()
            if item['status'] != 'running' or item['worker_id'] != claim['worker_id']:
                return True
            cancelled_here = item['data']['cancel_requested'] or time.time() >= claim['deadline']
            status = 'cancelled' if cancelled_here else result['status']
            record = {**item['data'], **{k: v for k, v in result.items() if k != 'status'},
                      'finished_at': now(), 'elapsed_ms': round((time.monotonic() - began) * 1000, 3)}
            if status != 'succeeded':
                record['verification'] = None
            if cancelled_here:
                record['error_category'] = 'cancelled' if item['data']['cancel_requested'] else 'elapsed_budget'
            connection.execute(update(agent_trials).where(agent_trials.c.id == claim['id']).values(status=status, data=record, lease_until=None))
    finally:
        stop.set()
        pulse.join(timeout=3)
    return True


def main():
    parser = argparse.ArgumentParser(description='Run queued EvalForge tasks on the supported Linux/Docker worker.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--once', action='store_true')
    mode.add_argument('--drain', action='store_true')
    parser.add_argument('--allow-live', action='store_true', help='Allow local Ollama inference outside the isolated task containers.')
    args = parser.parse_args()
    directory = Path(os.environ.get('EVALFORGE_DATA_DIR', '.data')).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    engine = open_database(f'sqlite:///{directory / "evalforge.db"}')
    print(agent_runner.capabilities()['message'], flush=True)
    try:
        while True:
            processed = work_once(engine, args.allow_live)
            if args.once or args.drain and not processed:
                break
            if not processed:
                time.sleep(2)
    except KeyboardInterrupt:
        print('Worker stopped; expired attempts remain interrupted until explicitly retried.', flush=True)
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
