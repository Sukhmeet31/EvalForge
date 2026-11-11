import platform
import secrets
import subprocess
from collections import Counter
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from .catalog import get_version
from .database import experiments, transaction, trials
from .run_schemas import ExperimentCreate
from .seed import digest, now

ADAPTER_VERSION = 'conversation-2.0'


def environment():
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
                configs.append({**value, 'hash': digest(value), 'source': 'Authored fixture execution' if config.provider == 'fixture' else 'OpenAI Responses API'})
            snapshot = {'dataset': dataset, 'rubric': rubric, 'cases': cases, 'configurations': configs,
                        'repetitions': body.repetitions, 'limits': body.limits.model_dump(), 'environment': runtime}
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
