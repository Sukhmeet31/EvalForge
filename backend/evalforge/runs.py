import os
import platform
import re
import secrets
import subprocess
import time
from collections import Counter
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, update

from .catalog import get_version
from .grading import VERSION as GRADER_VERSION
from .database import assignments, experiments, transaction, trials
from .run_schemas import ExperimentCreate
from .seed import digest, now

ADAPTER_VERSION = 'conversation-2.0'


def environment():
    revision = os.environ.get('RENDER_GIT_COMMIT', '')
    if not re.fullmatch(r'[a-f0-9]{40}', revision):
        try:
            revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=Path(__file__).resolve().parents[2],
                                      capture_output=True, text=True, timeout=3, check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            revision = None
    return {'python': platform.python_version(), 'platform': platform.system(), 'application_revision': revision,
            'adapter_version': ADAPTER_VERSION}


def get_data(connection, identifier):
    data = connection.execute(select(experiments.c.data).where(experiments.c.id == identifier)).scalar_one_or_none()
    if data is None:
        raise HTTPException(404, 'Experiment not found.')
    return data


def trial_rows(connection, identifier):
    return [dict(row) for row in connection.execute(select(trials).where(trials.c.experiment_id == identifier)
        .order_by(trials.c.case_id, trials.c.repetition, trials.c.config_id, trials.c.attempt)).mappings()]


def get_experiment(engine, identifier):
    with engine.connect() as connection:
        data = get_data(connection, identifier)
        if 'snapshot' not in data:
            raise HTTPException(404, 'This is the sample pilot, not a model experiment.')
        items = trial_rows(connection, identifier)
        return {'id': identifier, **data, 'trials': [{k: v for k, v in item.items() if k not in {'worker_id', 'lease_until'}} for item in items],
                'counts': dict(Counter(item['status'] for item in items))}


def list_experiments(engine):
    with engine.connect() as connection:
        return {'items': [{'id': row.id, 'title': row.data['title'], 'status': row.data['status'],
                           'provenance': row.data['provenance'], 'created_at': row.data['created_at']}
                          for row in connection.execute(select(experiments)) if 'snapshot' in row.data]}


def create_experiment(engine, body: ExperimentCreate):
    payload_hash = digest(body.model_dump())
    identifier = str(uuid4())
    runtime = environment()
    with transaction(engine) as connection:
        for existing in connection.execute(select(experiments)):
            if existing.data.get('request_id') == body.request_id:
                if existing.data.get('request_hash') != payload_hash:
                    raise HTTPException(409, 'That creation request was already used with different inputs.')
                identifier = existing.id
                break
        else:
            dataset = get_version(connection, body.dataset_id, 'dataset')
            rubric = get_version(connection, body.rubric_id, 'rubric')
            cases = [case for case in dataset['data']['cases'] if case['id'] in body.case_ids]
            if len(cases) != len(body.case_ids):
                raise HTTPException(422, 'Selected cases must belong to the selected dataset version.')
            configs = []
            for config in body.configurations:
                value = {**config.model_dump(), 'adapter_version': ADAPTER_VERSION, 'prompt_hash': digest(config.instructions)}
                configs.append({**value, 'hash': digest(value), 'source': 'Authored fixture execution' if config.provider == 'fixture' else 'Local Ollama API'})
            snapshot = {'dataset': dataset, 'rubric': rubric, 'cases': cases, 'configurations': configs,
                        'repetitions': body.repetitions, 'limits': body.limits.model_dump(), 'environment': runtime,
                        'grader_version': GRADER_VERSION}
            data = {'title': body.title, 'status': 'preparing', 'created_at': now(), 'snapshot': snapshot,
                    'snapshot_hash': digest(snapshot), 'request_id': body.request_id, 'request_hash': payload_hash,
                    'dataset_version': dataset['data']['version'], 'dataset_hash': dataset['hash'],
                    'rubric': rubric['data'], 'rubric_hash': rubric['hash'], 'configurations': configs,
                    'provenance': 'authored_fixtures' if body.configurations[0].provider == 'fixture' else 'live_provider',
                    'reviewer_key': secrets.token_urlsafe(32), 'reviewer': 'Local reviewer', 'cancel_requested': False,
                    'execution_started_at': None, 'imported': False}
            connection.execute(experiments.insert().values(id=identifier, data=data))
            for case in cases:
                for repetition in range(1, body.repetitions + 1):
                    for config in configs:
                        connection.execute(trials.insert().values(id=str(uuid4()), experiment_id=identifier, case_id=case['id'],
                            config_id=config['id'], repetition=repetition, attempt=1, status='queued',
                            data={'created_at': now(), 'previous_attempt_id': None, 'output': None, 'usage': None,
                                  'cost_usd': None, 'possibly_incurred_usage': False}))
    return get_experiment(engine, identifier)


def require_preparing(data):
    if data['status'] != 'preparing' or data.get('imported'):
        raise HTTPException(409, 'Execution is sealed for this experiment.')


def reviewer_keys(engine):
    with engine.connect() as connection:
        return [(row.id, row.data['reviewer_key']) for row in connection.execute(select(experiments))
                if row.data['status'] in {'open', 'finalized'}]


def open_review(engine, identifier):
    with transaction(engine) as connection:
        data = get_data(connection, identifier)
        if data['status'] in {'open', 'finalized'}:
            return {'pair_count': data.get('pair_count', 0), 'missing_pairs': data.get('missing_pairs', 0)}
        require_preparing(data)
        items = trial_rows(connection, identifier)
        if any(t['status'] in {'queued', 'running'} for t in items):
            raise HTTPException(409, 'Finish or cancel all attempts before opening blind review.')
        snapshot = data['snapshot']
        configurations = snapshot['configurations']
        pair_count = 0
        for case in snapshot['cases']:
            for repetition in range(1, snapshot['repetitions'] + 1):
                pair = []
                for config in configurations:
                    candidates = [t for t in items if t['case_id'] == case['id'] and t['config_id'] == config['id'] and t['repetition'] == repetition]
                    latest = max(candidates, key=lambda t: t['attempt'])
                    if latest['status'] == 'succeeded' and latest['data']['output']:
                        pair.append(latest)
                if len(pair) != 2:
                    continue
                pair_count += 1
                a, b = (0, 1) if secrets.randbelow(2) else (1, 0)
                response_map = {t['config_id']: t['data']['output'] for t in pair}
                case_data = {**case, 'responses': response_map, 'repetition': repetition,
                             'trial_ids': [t['id'] for t in pair], 'hash': digest(case)}
                connection.execute(assignments.insert().values(id=str(uuid4()), experiment_id=identifier, ordinal=pair_count,
                    case_data=case_data, a_key=pair[a]['config_id'], b_key=pair[b]['config_id'], status='pending'))
        scheduled = len(snapshot['cases']) * snapshot['repetitions']
        connection.execute(update(experiments).where(experiments.c.id == identifier).values(data={**data, 'status': 'open',
            'pair_count': pair_count, 'scheduled_pairs': scheduled, 'missing_pairs': scheduled - pair_count, 'review_opened_at': now()}))
    return {'pair_count': pair_count, 'missing_pairs': scheduled - pair_count}


def cancel(engine, identifier):
    with transaction(engine) as connection:
        data = get_data(connection, identifier)
        require_preparing(data)
        connection.execute(update(experiments).where(experiments.c.id == identifier).values(data={**data, 'cancel_requested': True}))
        for item in trial_rows(connection, identifier):
            if item['status'] == 'queued':
                connection.execute(update(trials).where(trials.c.id == item['id']).values(status='cancelled',
                    data={**item['data'], 'finished_at': now(), 'error_category': 'cancelled'}))
            elif item['status'] == 'running':
                # Keep the lease active, but cancellation belongs to this attempt forever.
                connection.execute(update(trials).where(trials.c.id == item['id']).values(
                    data={**item['data'], 'cancel_requested': True}))
    return get_experiment(engine, identifier)


def retry(engine, identifier, trial_id):
    with transaction(engine) as connection:
        data = get_data(connection, identifier)
        require_preparing(data)
        items = trial_rows(connection, identifier)
        item = next((i for i in items if i['id'] == trial_id), None)
        if item is None:
            raise HTTPException(404, 'Attempt not found in this experiment.')
        if item['status'] not in {'interrupted', 'infrastructure_error', 'model_failed', 'cancelled'}:
            raise HTTPException(409, 'Only an unsuccessful closed attempt can be retried.')
        if any(t['case_id'] == item['case_id'] and t['config_id'] == item['config_id'] and t['repetition'] == item['repetition']
               and t['attempt'] > item['attempt'] for t in items):
            raise HTTPException(409, 'This attempt already has a retry.')
        limits = data['snapshot']['limits']
        if len(items) >= limits['max_attempts']:
            raise HTTPException(409, 'The experiment attempt budget is exhausted. Create a new experiment with new limits.')
        started = data.get('execution_started_at')
        if started is not None and time.time() - started >= limits['max_elapsed_seconds']:
            raise HTTPException(409, 'The elapsed-time budget is exhausted. Create a new experiment.')
        connection.execute(trials.insert().values(id=str(uuid4()), experiment_id=identifier, case_id=item['case_id'],
            config_id=item['config_id'], repetition=item['repetition'], attempt=item['attempt'] + 1, status='queued',
            data={'created_at': now(), 'previous_attempt_id': item['id'], 'output': None, 'usage': None,
                  'cost_usd': None, 'possibly_incurred_usage': False}))
        connection.execute(update(experiments).where(experiments.c.id == identifier).values(data={**data, 'cancel_requested': False}))
    return get_experiment(engine, identifier)
