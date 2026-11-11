"""A separate durable worker. No API background jobs and no automatic retries."""
import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, update

from . import providers
from .database import agent_trials, experiments, open_database, transaction, trials
from .runs import get_data
from .seed import digest, now


def recover_expired(engine):
    with transaction(engine) as connection:
        for item in connection.execute(select(trials).where(trials.c.status == 'running', trials.c.lease_until < time.time())).mappings():
            connection.execute(update(trials).where(trials.c.id == item['id']).values(status='interrupted', lease_until=None,
                data={**item['data'], 'finished_at': now(), 'error_category': 'worker_interrupted',
                      'error_message': 'Worker lease expired. Retry explicitly to create a new attempt.', 'possibly_incurred_usage': True}))


def claim_next(engine, allow_live=False):
    recover_expired(engine)
    inventory = providers.local_inventory() if allow_live else None
    with transaction(engine) as connection:
        if connection.execute(select(trials.c.id).where(trials.c.status == 'running')).first() or connection.execute(select(agent_trials.c.id).where(agent_trials.c.status == 'running')).first():
            return None
        for item in connection.execute(select(trials).where(trials.c.status == 'queued')).mappings():
            data = get_data(connection, item['experiment_id'])
            if data['status'] != 'preparing' or data.get('imported'):
                continue
            snapshot = data['snapshot']
            started = data.get('execution_started_at')
            expired = started is not None and time.time() - started >= snapshot['limits']['max_elapsed_seconds']
            if data['cancel_requested'] or expired:
                connection.execute(update(trials).where(trials.c.id == item['id']).values(status='cancelled',
                    data={**item['data'], 'finished_at': now(), 'error_category': 'elapsed_budget' if expired else 'cancelled'}))
                continue
            config = next(c for c in snapshot['configurations'] if c['id'] == item['config_id'])
            if config['provider'] != 'fixture' and (not allow_live or not providers.ready_model(config, inventory)):
                continue
            if started is None:
                started = time.time()
                connection.execute(update(experiments).where(experiments.c.id == item['experiment_id']).values(
                    data={**data, 'execution_started_at': started}))
            remaining = snapshot['limits']['max_elapsed_seconds'] - (time.time() - started)
            timeout = min(snapshot['limits']['request_timeout_seconds'], remaining)
            token = str(uuid4())
            attempt_data = {**item['data'], 'started_at': now(), 'timeout_seconds': timeout}
            connection.execute(update(trials).where(trials.c.id == item['id']).values(status='running', worker_id=token,
                lease_until=time.time() + 10, data=attempt_data))
            return {**dict(item), 'worker_id': token, 'data': attempt_data, 'config': {**config, 'max_output_tokens': snapshot['limits']['max_output_tokens']},
                    'case': next(c for c in snapshot['cases'] if c['id'] == item['case_id']), 'timeout_seconds': timeout}
    return None


def heartbeat(engine, claim, stop):
    while not stop.wait(1):
        try:
            with transaction(engine) as connection:
                connection.execute(update(trials).where(trials.c.id == claim['id'], trials.c.worker_id == claim['worker_id'],
                    trials.c.status == 'running').values(lease_until=time.time() + 10))
        except Exception:
            # Expiry is the recovery path; never print database/provider content.
            return


def execute_bounded(claim):
    if claim['config']['provider'] == 'fixture':
        return providers.execute(claim['config'], claim['case'], claim['timeout_seconds'])
    # Killing this child bounds total wall time, including slow HTTP/DNS/read paths.
    payload = {k: claim[k] for k in ('config', 'case', 'timeout_seconds')}
    try:
        result = subprocess.run([sys.executable, '-m', 'evalforge.providers'], input=json.dumps(payload),
            capture_output=True, text=True, encoding='utf-8', timeout=claim['timeout_seconds'], check=True)
        return providers.ProviderResult(**json.loads(result.stdout))
    except subprocess.TimeoutExpired:
        return providers.failure('request_timeout', 'Request deadline exceeded. The connection was closed; local generation may have started.', True)
    except Exception:
        return providers.failure('provider_process_error', 'The provider process failed; retry requires an explicit new attempt.', True)


def work_once(engine, allow_live=False):
    claim = claim_next(engine, allow_live)
    if claim is None:
        return False
    stop = threading.Event()
    pulse = threading.Thread(target=heartbeat, args=(engine, claim, stop), daemon=True)
    pulse.start()
    started = time.monotonic()
    try:
        result = execute_bounded(claim)
        with transaction(engine) as connection:
            item = connection.execute(select(trials).where(trials.c.id == claim['id'])).mappings().one()
            if item['status'] != 'running' or item['worker_id'] != claim['worker_id']:
                return True
            experiment = get_data(connection, claim['experiment_id'])
            status = 'cancelled' if experiment['cancel_requested'] or item['data'].get('cancel_requested') else result.status
            record = {**item['data'], **result.as_dict(), 'finished_at': now(),
                      'latency_ms': round((time.monotonic() - started) * 1000, 3),
                      'output_hash': digest(result.output) if result.output is not None else None}
            record.pop('status', None)
            connection.execute(update(trials).where(trials.c.id == claim['id']).values(status=status, data=record, lease_until=None))
    finally:
        stop.set()
        pulse.join(timeout=2)
    return True


def main():
    parser = argparse.ArgumentParser(description='Run queued EvalForge conversation attempts. One worker at a time per database.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--once', action='store_true', help='Process at most one eligible attempt.')
    mode.add_argument('--drain', action='store_true', help='Process eligible attempts until none remain.')
    parser.add_argument('--allow-live', action='store_true', help='Allow local Ollama generation. Cloud models remain blocked.')
    args = parser.parse_args()
    directory = Path(os.environ.get('EVALFORGE_DATA_DIR', '.data')).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    engine = open_database(f'sqlite:///{directory / "evalforge.db"}')
    print('EvalForge worker: local Ollama enabled.' if args.allow_live else 'EvalForge worker: fixture execution only.', flush=True)
    try:
        while True:
            processed = work_once(engine, args.allow_live)
            if args.once or (args.drain and not processed):
                break
            if not processed:
                time.sleep(2)
    except KeyboardInterrupt:
        print('Worker stopped. Any expired running lease becomes interrupted; no automatic retry.', flush=True)
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
