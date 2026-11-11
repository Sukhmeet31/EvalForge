import json
from collections import Counter

from fastapi import HTTPException
from sqlalchemy import select, update

from .database import assignments, experiments, transaction
from .schemas import DIMENSIONS, Submission
from .seed import digest, now


def experiment(connection, experiment_id='pilot-01'):
    data = connection.execute(select(experiments.c.data).where(experiments.c.id == experiment_id)).scalar_one_or_none()
    if data is None:
        raise HTTPException(404, 'Experiment not found.')
    return data


def rows(connection, experiment_id='pilot-01'):
    return connection.execute(select(assignments).where(assignments.c.experiment_id == experiment_id).order_by(assignments.c.ordinal)).mappings().all()


def row(connection, assignment_id, experiment_id='pilot-01'):
    result = connection.execute(select(assignments).where(assignments.c.id == assignment_id, assignments.c.experiment_id == experiment_id)).mappings().first()
    if result is None:
        raise HTTPException(404, 'Comparison not found.')
    return result


def require_open(connection, experiment_id='pilot-01'):
    if experiment(connection, experiment_id)['status'] != 'open':
        raise HTTPException(409, 'This experiment is finalized. Blind collection is closed.')


def responses(item):
    return {side: item['case_data']['responses'][item[f'{side.lower()}_key']] for side in ('A', 'B')}


def workspace(engine, experiment_id='pilot-01'):
    with engine.connect() as connection:
        data = experiment(connection, experiment_id)
        counts = Counter(item['status'] for item in rows(connection, experiment_id))
        return {
            'id': experiment_id, 'title': data['title'], 'status': data['status'],
            'dataset_version': data['dataset_version'], 'rubric_version': data['rubric']['version'],
            'total': sum(counts.values()), 'submitted': counts['submitted'],
            'pending': counts['pending'], 'abandoned': counts['abandoned'],
            'configuration_count': len(data['configurations']), 'reviewer_key': data['reviewer_key'],
            'provenance': data['provenance'], 'created_at': data['created_at'],
            'missing_pairs': data.get('missing_pairs', 0), 'imported': data.get('imported', False),
        }


def list_assignments(engine, experiment_id='pilot-01'):
    with engine.connect() as connection:
        return {'experiment_status': experiment(connection, experiment_id)['status'], 'items': [
            {'id': item['id'], 'ordinal': item['ordinal'], 'title': item['case_data']['title'],
             'category': item['case_data']['category'], 'status': item['status']}
            for item in rows(connection, experiment_id)]}


def blind_assignment(engine, assignment_id, experiment_id='pilot-01'):
    with engine.connect() as connection:
        data, item = experiment(connection, experiment_id), row(connection, assignment_id, experiment_id)
        case = item['case_data']
        return {
            'id': item['id'], 'ordinal': item['ordinal'], 'title': case['title'],
            'category': case['category'], 'prompt': case['prompt'], 'context': case['context'],
            'responses': responses(item), 'rubric': data['rubric'], 'status': item['status'],
            'experiment_status': data['status'], 'draft': item['draft'], 'review': item['review'],
            'submitted_at': item['submitted_at'], 'provenance': data['provenance'],
        }


def save_draft(engine, assignment_id, data, experiment_id='pilot-01'):
    if len(json.dumps(data)) > 40000:
        raise HTTPException(422, 'The draft is too large.')
    with transaction(engine) as connection:
        item = row(connection, assignment_id, experiment_id)
        require_open(connection, experiment_id)
        if item['status'] != 'pending':
            raise HTTPException(409, 'This comparison is already closed.')
        connection.execute(update(assignments).where(assignments.c.id == assignment_id).values(draft=data))
    return {'saved': True}


def submit_review(engine, assignment_id, submission: Submission, experiment_id='pilot-01'):
    payload = submission.model_dump()
    fingerprint = digest(payload)
    with transaction(engine) as connection:
        item = row(connection, assignment_id, experiment_id)
        if item['status'] == 'submitted':
            if item['payload_hash'] == fingerprint:
                return item['receipt']
            raise HTTPException(409, 'This review was already submitted. Revisions are not available in this milestone.')
        require_open(connection, experiment_id)
        if item['status'] != 'pending':
            raise HTTPException(409, 'This comparison is closed.')
        text = responses(item)
        for evidence in submission.evidence:
            if evidence.kind == 'passage':
                response = text[evidence.side]
                if evidence.end > len(response) or response[evidence.start:evidence.end] != evidence.quote:
                    raise HTTPException(422, 'The evidence quote must exactly match the selected response span.')
        timestamp = now()
        receipt = {'id': assignment_id, 'status': 'submitted', 'submitted_at': timestamp}
        connection.execute(update(assignments).where(assignments.c.id == assignment_id).values(
            status='submitted', review=payload, draft=None, submitted_at=timestamp,
            payload_hash=fingerprint, receipt=receipt))
        return receipt


def finalize(engine, abandon_pending, experiment_id='pilot-01'):
    with transaction(engine) as connection:
        data = experiment(connection, experiment_id)
        if data['status'] == 'finalized':
            return {'status': 'finalized'}
        require_open(connection, experiment_id)
        pending = [item for item in rows(connection, experiment_id) if item['status'] == 'pending']
        if pending and not abandon_pending:
            raise HTTPException(409, f'{len(pending)} comparisons are still pending. Submit them or explicitly abandon them.')
        connection.execute(update(assignments).where(assignments.c.experiment_id == experiment_id, assignments.c.status == 'pending').values(status='abandoned'))
        connection.execute(update(experiments).where(experiments.c.id == experiment_id).values(
            data={**data, 'status': 'finalized', 'finalized_at': now()}))
    return {'status': 'finalized'}


def finalized_snapshot(engine, experiment_id='pilot-01'):
    with engine.connect() as connection:
        data = experiment(connection, experiment_id)
        if data['status'] != 'finalized':
            raise HTTPException(409, 'Finalize the experiment before revealing identities or exporting reviews.')
        return data, [dict(item) for item in rows(connection, experiment_id)]


def report(engine, experiment_id='pilot-01'):
    data, items = finalized_snapshot(engine, experiment_id)
    reviews = [item for item in items if item['status'] == 'submitted']
    outcomes = Counter(item['review']['outcome'] for item in reviews)
    decisive = outcomes['A'] + outcomes['B']
    configurations = []
    for config in data['configurations']:
        wins = 0
        values = {dimension: [] for dimension in DIMENSIONS}
        for item in reviews:
            side = 'A' if item['a_key'] == config['id'] else 'B'
            wins += item['review']['outcome'] == side
            for dimension, value in item['review']['ratings'][side].items():
                if value is not None:
                    values[dimension].append(value)
        configurations.append({**config, 'wins': wins, 'win_share': wins / decisive if decisive else None,
            'ratings': {dimension: {'mean': sum(scores) / len(scores) if scores else None, 'count': len(scores)}
                        for dimension, scores in values.items()}})
    return {
        'title': data['title'], 'status': 'finalized', 'provenance': data['provenance'],
        'total': len(items), 'submitted': len(reviews), 'abandoned': len(items) - len(reviews),
        'outcomes': {outcome: outcomes[outcome] for outcome in ('A', 'B', 'tie', 'insufficient_evidence')},
        'decisive_reviews': decisive, 'configurations': configurations,
        'reviewer_count': 1 if reviews else 0, 'reviewer_agreement': None, 'latency_ms': None, 'cost_usd': None,
        'dataset_version': data['dataset_version'], 'dataset_hash': data['dataset_hash'],
        'rubric_version': data['rubric']['version'], 'rubric_hash': data['rubric_hash'],
        'finalized_at': data['finalized_at'],
        'experiment_id': experiment_id, 'missing_pairs': data.get('missing_pairs', 0),
        'scheduled_pairs': data.get('scheduled_pairs', len(items)), 'imported': data.get('imported', False),
    }


def export_records(engine):
    data, items = finalized_snapshot(engine)
    safe_data = {key: value for key, value in data.items() if key != 'reviewer_key'}
    return {'schema_version': 'pilot-export-1', 'provenance': 'authored_fixtures',
            'experiment': safe_data, 'assignments': items, 'exported_at': now(),
            'limitations': ['Milestone 1 export; portable import is planned for a later milestone.',
                            'Authored sample responses; no live model measurements.']}
