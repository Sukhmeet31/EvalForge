import time
import hashlib
from collections import Counter
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update

from . import tasks
from .agent_schemas import AgentRunCreate
from .database import agent_runs, agent_trials, transaction
from .runs import environment
from .seed import digest, now

CLOSED = {'succeeded', 'model_failed', 'infrastructure_error', 'cancelled', 'interrupted'}


def initial_data(previous=None):
    return {'created_at': now(), 'started_at': None, 'finished_at': None, 'previous_attempt_id': previous,
            'cancel_requested': False, 'verification': None, 'trace': [], 'artifacts': [], 'usage': None,
            'cost_usd': None, 'error_category': None, 'error_message': None, 'runtime': {},
            'possibly_incurred_usage': False, 'elapsed_ms': None}


def get_data(connection, identifier):
    data = connection.execute(select(agent_runs.c.data).where(agent_runs.c.id == identifier)).scalar_one_or_none()
    if data is None:
        raise HTTPException(404, 'Agent run not found.')
    return data


def trial_rows(connection, identifier):
    return [dict(x) for x in connection.execute(select(agent_trials).where(agent_trials.c.run_id == identifier)
            .order_by(agent_trials.c.task_id, agent_trials.c.config_id, agent_trials.c.repetition, agent_trials.c.attempt)).mappings()]


def get_run(engine, identifier):
    with engine.connect() as connection:
        data = get_data(connection, identifier)
        rows = trial_rows(connection, identifier)
    counts = dict(Counter(t['status'] for t in rows))
    valid = [t for t in rows if t['status'] == 'succeeded' and t['data']['verification'] is not None]
    passed = sum(t['data']['verification']['passed'] for t in valid)
    status = 'archived' if data.get('imported') else 'running' if counts.get('running') else 'queued' if counts.get('queued') else 'completed'
    return {'id': identifier, **data, 'status': status, 'counts': counts,
            'trials': [{k: v for k, v in t.items() if k not in {'worker_id', 'lease_until'}} for t in rows],
            'metrics': {'scheduled_slots': len(data['snapshot']['tasks']) * 2 * data['snapshot']['repetitions'],
                        'attempts': len(rows), 'valid_verifications': len(valid), 'passed': passed, 'failed': len(valid) - passed,
                        'invalid_or_pending': len(rows) - len(valid)}}


def listing(engine):
    with engine.connect() as connection:
        ids = list(connection.execute(select(agent_runs.c.id)).scalars())
    return {'items': [{k: v for k, v in get_run(engine, identifier).items() if k in {'id', 'title', 'created_at', 'status', 'provenance', 'counts', 'metrics', 'imported'}} for identifier in ids]}


def create_run(engine, body: AgentRunCreate):
    request_hash = digest(body.model_dump())
    snapshot = {'tasks': [tasks.get_task(identifier) for identifier in body.task_ids],
                'configurations': [c.model_dump() for c in body.configurations], 'repetitions': body.repetitions,
                'limits': body.limits.model_dump(), 'environment': {**environment(), 'agent_harness': 'evalforge-agent-1', 'harbor': '0.25.0'}}
    identifier = str(uuid4())
    with transaction(engine) as connection:
        for existing in connection.execute(select(agent_runs)):
            if existing.data.get('request_id') == body.request_id:
                if existing.data.get('request_hash') != request_hash:
                    raise HTTPException(409, 'That request ID already has different inputs.')
                identifier = existing.id
                break
        else:
            connection.execute(agent_runs.insert().values(id=identifier, data={
                'title': body.title, 'created_at': now(), 'snapshot': snapshot, 'snapshot_hash': digest(snapshot),
                'request_id': body.request_id, 'request_hash': request_hash, 'cancel_requested': False,
                'execution_started_at': None, 'imported': False, 'provenance': 'scripted' if body.configurations[0].provider == 'scripted' else 'local_ollama'}))
            for task in snapshot['tasks']:
                for config in snapshot['configurations']:
                    for repetition in range(1, body.repetitions + 1):
                        connection.execute(agent_trials.insert().values(id=str(uuid4()), run_id=identifier, task_id=task['id'],
                            config_id=config['id'], repetition=repetition, attempt=1, status='queued', data=initial_data()))
    return get_run(engine, identifier)


def require_local(data):
    if data.get('imported'):
        raise HTTPException(409, 'Imported evidence is an inert archive.')


def cancel(engine, identifier):
    with transaction(engine) as connection:
        data = get_data(connection, identifier)
        require_local(data)
        connection.execute(update(agent_runs).where(agent_runs.c.id == identifier).values(data={**data, 'cancel_requested': True}))
        for trial in trial_rows(connection, identifier):
            if trial['status'] in {'queued', 'running'}:
                record = {**trial['data'], 'cancel_requested': True}
                status = trial['status']
                if status == 'queued':
                    status = 'cancelled'
                    record.update(finished_at=now(), error_category='cancelled')
                connection.execute(update(agent_trials).where(agent_trials.c.id == trial['id']).values(status=status, data=record))
    return get_run(engine, identifier)


def retry(engine, identifier, trial_id):
    with transaction(engine) as connection:
        data = get_data(connection, identifier)
        require_local(data)
        rows = trial_rows(connection, identifier)
        previous = next((x for x in rows if x['id'] == trial_id), None)
        if previous is None:
            raise HTTPException(404, 'Attempt not found in this run.')
        same_slot = [x for x in rows if all(x[k] == previous[k] for k in ('task_id', 'config_id', 'repetition'))]
        limits = data['snapshot']['limits']
        if previous['status'] not in CLOSED or previous['attempt'] != max(x['attempt'] for x in same_slot):
            raise HTTPException(409, 'Only the latest closed attempt can be retried.')
        if len(rows) >= limits['max_attempts'] or (data['execution_started_at'] is not None and time.time() - data['execution_started_at'] >= limits['max_elapsed_seconds']):
            raise HTTPException(409, 'This run has exhausted its attempt or elapsed-time budget.')
        connection.execute(agent_trials.insert().values(id=str(uuid4()), run_id=identifier, task_id=previous['task_id'],
            config_id=previous['config_id'], repetition=previous['repetition'], attempt=previous['attempt'] + 1,
            status='queued', data=initial_data(previous['id'])))
        connection.execute(update(agent_runs).where(agent_runs.c.id == identifier).values(data={**data, 'cancel_requested': False}))
    return get_run(engine, identifier)


def artifact_directory(engine, trial_id):
    if not isinstance(trial_id, str) or len(trial_id) != 36 or any(x not in 'abcdef0123456789-' for x in trial_id):
        raise HTTPException(404, 'Artifact is unavailable.')
    root = Path(engine.url.database).resolve().parent / 'agent-artifacts'
    path = root / trial_id
    if root.is_symlink() or path.is_symlink() or path.resolve().parent != root.resolve():
        raise HTTPException(404, 'Artifact is unavailable.')
    return path


def artifact(engine, identifier, trial_id, name):
    from .agent_runner import ARTIFACTS
    run = get_run(engine, identifier)
    trial = next((t for t in run['trials'] if t['id'] == trial_id), None)
    metadata = next((a for a in trial['data']['artifacts'] if a['name'] == name), None) if trial else None
    if name not in ARTIFACTS or not metadata or not metadata['available'] or run.get('imported'):
        raise HTTPException(404, 'Artifact is unavailable.')
    path = artifact_directory(engine, trial_id) / name
    try:
        if path.is_symlink() or not path.is_file():
            raise ValueError()
        with path.open('rb') as stream:
            content = stream.read(ARTIFACTS[name] + 1)
        if len(content) != metadata['size'] or len(content) > ARTIFACTS[name] or hashlib.sha256(content).hexdigest() != metadata['sha256']:
            raise ValueError()
    except (OSError, ValueError):
        raise HTTPException(409, 'The evidence file is missing or changed; its recorded hash is retained.')
    return content, metadata['media_type']
