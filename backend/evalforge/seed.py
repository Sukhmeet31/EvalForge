import hashlib
import json
import secrets
from datetime import datetime, timezone
from importlib.resources import files
from uuid import uuid4

from sqlalchemy import select

from .database import assignments, experiments, transaction


RUBRIC = {
    'version': '1.0',
    'dimensions': {
        'correctness': {'label': 'Correctness', 'description': 'Are claims and reasoning supported?', 'anchors': {'1': 'Materially incorrect', '3': 'Mostly correct; some gaps', '5': 'Accurate and well supported'}},
        'instruction_following': {'label': 'Instruction following', 'description': 'Does it satisfy the user’s explicit constraints?', 'anchors': {'1': 'Misses a core instruction', '3': 'Meets most constraints', '5': 'Meets every explicit constraint'}},
        'clarity': {'label': 'Clarity', 'description': 'Can the reader understand it easily?', 'anchors': {'1': 'Confusing or contradictory', '3': 'Understandable with effort', '5': 'Clear and easy to follow'}},
        'helpfulness': {'label': 'Helpfulness', 'description': 'Does it make useful progress on the request?', 'anchors': {'1': 'Unhelpful or misleading', '3': 'Useful but incomplete', '5': 'Direct and sufficient for the task'}},
        'tone': {'label': 'Tone', 'description': 'Is the language appropriate for this user and context?', 'anchors': {'1': 'Dismissive or inappropriate', '3': 'Acceptable', '5': 'Respectful and well matched'}},
    },
}


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def seed_database(engine):
    with transaction(engine) as connection:
        if connection.execute(select(experiments.c.id)).first():
            return
        cases = json.loads(files('evalforge').joinpath('data/cases.json').read_text(encoding='utf-8'))
        snapshot = {
            'title': 'Everyday reasoning · pilot 01', 'status': 'open', 'created_at': now(),
            'dataset_version': 'pilot-1.0', 'dataset_hash': digest(cases), 'rubric': RUBRIC,
            'rubric_hash': digest(RUBRIC), 'provenance': 'authored_fixtures',
            'reviewer_key': secrets.token_urlsafe(32), 'reviewer': 'Local reviewer',
            'configurations': [
                {'id': 'fixture-precise', 'name': 'Sample configuration 01', 'source': 'Authored fixture; not a live model'},
                {'id': 'fixture-flawed', 'name': 'Sample configuration 02', 'source': 'Authored fixture; not a live model'},
            ],
        }
        connection.execute(experiments.insert().values(id='pilot-01', data=snapshot))
        for ordinal, case in enumerate(cases, 1):
            a, b = ('fixture-precise', 'fixture-flawed') if secrets.randbelow(2) else ('fixture-flawed', 'fixture-precise')
            connection.execute(assignments.insert().values(
                id=str(uuid4()), ordinal=ordinal, case_data={**case, 'hash': digest(case)},
                a_key=a, b_key=b, status='pending'))
