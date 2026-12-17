"""Versioned, inert conversation records. Imports never schedule model execution."""
import json
import math
import re
import secrets
from copy import deepcopy
from datetime import datetime

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select

from .database import assignments, experiments, review_revisions, transaction, trials, versions
from .grading import SUPPORTED_VERSIONS, grade
from .run_schemas import Configuration, Dataset, Limits, RubricVersion
from .runs import get_data, get_experiment, trial_rows
from .schemas import DraftData, Submission
from .seed import digest, now
from .service import grading_inputs, revision_history, rows

SCHEMA = 'evalforge-conversations-2'
EXPERIMENT_FIELDS = {'title', 'status', 'created_at', 'snapshot', 'snapshot_hash', 'dataset_version', 'dataset_hash',
    'rubric', 'rubric_hash', 'configurations', 'provenance', 'reviewer', 'cancel_requested', 'execution_started_at',
    'pair_count', 'scheduled_pairs', 'missing_pairs', 'review_opened_at', 'finalized_at', 'grades'}
TRIAL_FIELDS = {'id', 'experiment_id', 'case_id', 'config_id', 'repetition', 'attempt', 'status', 'data'}
ATTEMPT_FIELDS = {'created_at', 'previous_attempt_id', 'output', 'usage', 'cost_usd', 'possibly_incurred_usage',
    'started_at', 'timeout_seconds', 'finished_at', 'reported_model', 'error_category', 'error_message',
    'provider_metadata', 'latency_ms', 'output_hash', 'cancel_requested'}
ASSIGNMENT_FIELDS = {'id', 'experiment_id', 'ordinal', 'case_data', 'a_key', 'b_key', 'status', 'draft', 'review',
    'submitted_at', 'payload_hash', 'receipt'}
CLOSED_STATES = {'succeeded', 'model_failed', 'infrastructure_error', 'cancelled', 'interrupted'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keys(value, allowed, required=()):
    require(isinstance(value, dict) and set(value) <= allowed and set(required) <= set(value), 'Invalid fields in portable record.')


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,159}', value), 'Invalid record identifier.')


def timestamp(value):
    require(isinstance(value, str) and 1 <= len(value) <= 64, 'Invalid timestamp.')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    require(parsed.tzinfo is not None, 'Timestamps require an explicit timezone.')


def number(value, maximum):
    require(type(value) in (int, float) and math.isfinite(value) and 0 <= value <= maximum, 'Invalid numeric measurement.')


def optional_text(value, maximum):
    require(value is None or isinstance(value, str) and len(value) <= maximum, 'Invalid text field.')


def export_bundle(engine, identifier):
    with engine.connect() as connection:
        connection.exec_driver_sql('BEGIN')
        data = get_data(connection, identifier)
        if 'snapshot' not in data:
            raise HTTPException(409, 'The original pilot uses its legacy evidence export.')
        items = trial_rows(connection, identifier)
        if data['status'] not in {'open', 'finalized'} or any(t['status'] not in CLOSED_STATES for t in items):
            raise HTTPException(409, 'Close execution and open review before exporting a portable record.')
        assignment_records = [dict(item) for item in rows(connection, identifier)]
        for item in assignment_records:
            history = revision_history(connection, item['id'])
            if history:
                item['revision_history'] = history
        payload = {'schema_version': SCHEMA, 'source_id': identifier,
                   'experiment': {k: v for k, v in data.items() if k in EXPERIMENT_FIELDS},
                   'trials': [{k: v for k, v in item.items() if k in TRIAL_FIELDS} for item in items],
                   'assignments': assignment_records, 'artifact_manifest': []}
        return {**payload, 'content_hash': digest(payload)}


def validate_bundle(body):
    keys(body, {'schema_version', 'source_id', 'experiment', 'trials', 'assignments', 'artifact_manifest', 'content_hash'},
         {'schema_version', 'source_id', 'experiment', 'trials', 'assignments', 'artifact_manifest', 'content_hash'})
    require(body['schema_version'] == SCHEMA, 'Unsupported portable schema version.')
    require(body['content_hash'] == digest({k: v for k, v in body.items() if k != 'content_hash'}), 'Bundle checksum does not match.')
    identifier(body['source_id'])
    require(body['artifact_manifest'] == [], 'This conversation format has no external artifacts.')
    data = body['experiment']
    keys(data, EXPERIMENT_FIELDS, EXPERIMENT_FIELDS - {'finalized_at', 'grades'})
    require(data['status'] in {'open', 'finalized'}, 'Only sealed review records can be imported.')
    require(data['provenance'] in {'authored_fixtures', 'live_provider'}, 'Invalid source provenance.')
    require(isinstance(data['title'], str) and 0 < len(data['title']) <= 150, 'Invalid experiment title.')
    timestamp(data['created_at'])
    timestamp(data['review_opened_at'])
    if data['status'] == 'finalized':
        timestamp(data['finalized_at'])
    elif 'finalized_at' in data:
        raise ValueError('An open collection cannot have a finalization timestamp.')
    require(isinstance(data['reviewer'], str) and 0 < len(data['reviewer']) <= 150, 'Invalid declared reviewer.')
    require(type(data['cancel_requested']) is bool, 'Invalid cancellation flag.')
    if data['execution_started_at'] is not None:
        number(data['execution_started_at'], 10**12)
    for key in ('pair_count', 'scheduled_pairs', 'missing_pairs'):
        require(type(data[key]) is int and 0 <= data[key] <= 150, 'Invalid pair count.')
    snapshot = data['snapshot']
    keys(snapshot, {'dataset', 'rubric', 'cases', 'configurations', 'repetitions', 'limits', 'environment', 'grader_version'},
         {'dataset', 'rubric', 'cases', 'configurations', 'repetitions', 'limits', 'environment'})
    require(snapshot.get('grader_version', 'exact-output-v1') in SUPPORTED_VERSIONS, 'Unknown grader version.')
    require(digest(snapshot) == data['snapshot_hash'], 'Snapshot checksum does not match.')
    for kind, schema in [('dataset', Dataset), ('rubric', RubricVersion)]:
        version = snapshot[kind]
        keys(version, {'id', 'kind', 'hash', 'data'}, {'id', 'kind', 'hash', 'data'})
        schema.model_validate(version['data'])
        require(version['kind'] == kind and version['hash'] == digest(version['data']) and version['id'] == f"{kind}-{version['hash']}", 'Invalid immutable version hash.')
    limits = Limits.model_validate(snapshot['limits'])
    keys(snapshot['environment'], {'python', 'platform', 'application_revision', 'adapter_version'}, {'python', 'platform', 'adapter_version'})
    require(all(v is None or isinstance(v, str) and len(v) <= 200 for v in snapshot['environment'].values()), 'Invalid environment record.')
    require(type(snapshot['repetitions']) is int and 1 <= snapshot['repetitions'] <= 3, 'Invalid repetitions.')
    selected = snapshot['cases']
    require(isinstance(selected, list) and 1 <= len(selected) <= 50, 'Invalid selected cases.')
    case_map = {c['id']: c for c in snapshot['dataset']['data']['cases']}
    require(len({c['id'] for c in selected}) == len(selected) and all(case_map.get(c['id']) == c for c in selected), 'Selected case snapshot mismatch.')
    case_map = {c['id']: c for c in selected}
    configs = snapshot['configurations']
    require(isinstance(configs, list) and len(configs) == 2, 'Exactly two configurations are required.')
    for config in configs:
        keys(config, set(Configuration.model_fields) | {'adapter_version', 'prompt_hash', 'hash', 'source'}, {'hash', 'adapter_version', 'prompt_hash', 'source'})
        Configuration.model_validate({k: v for k, v in config.items() if k in Configuration.model_fields})
        require(isinstance(config['source'], str) and 0 < len(config['source']) <= 200, 'Invalid configuration source.')
        require(isinstance(config['adapter_version'], str) and 0 < len(config['adapter_version']) <= 150, 'Invalid adapter version.')
        require(config['prompt_hash'] == digest(config['instructions']) and config['hash'] == digest({k: v for k, v in config.items() if k not in {'hash', 'source'}}), 'Configuration checksum mismatch.')
    config_map = {c['id']: c for c in configs}
    require(len(config_map) == 2 and len({c['provider'] for c in configs}) == 1, 'Invalid configuration pairing.')
    require(data['configurations'] == configs and data['rubric'] == snapshot['rubric']['data'], 'Experiment copies do not match immutable snapshots.')
    require(data.get('dataset_hash') == snapshot['dataset']['hash'] and data.get('rubric_hash') == snapshot['rubric']['hash'], 'Experiment version hash mismatch.')
    require(data['dataset_version'] == snapshot['dataset']['data']['version'], 'Dataset version mismatch.')
    require(isinstance(body['trials'], list) and 1 <= len(body['trials']) <= limits.max_attempts, 'Invalid attempt count.')
    trial_map = {}
    slots = set()
    for trial in body['trials']:
        keys(trial, TRIAL_FIELDS, TRIAL_FIELDS)
        identifier(trial['id'])
        require(trial['id'] not in trial_map and trial['experiment_id'] == body['source_id'], 'Duplicate or foreign attempt ID.')
        require(trial['status'] in CLOSED_STATES and trial['case_id'] in case_map and trial['config_id'] in config_map, 'Unknown case/configuration or active attempt.')
        require(type(trial['repetition']) is int and 1 <= trial['repetition'] <= snapshot['repetitions'] and type(trial['attempt']) is int and 1 <= trial['attempt'] <= 400, 'Invalid attempt index.')
        slot = (trial['case_id'], trial['config_id'], trial['repetition'], trial['attempt'])
        require(slot not in slots, 'Duplicate attempt slot.')
        slots.add(slot)
        record = trial['data']
        keys(record, ATTEMPT_FIELDS, {'created_at', 'finished_at', 'previous_attempt_id', 'output', 'usage', 'cost_usd', 'possibly_incurred_usage'})
        timestamp(record['created_at'])
        timestamp(record['finished_at'])
        if 'started_at' in record:
            timestamp(record['started_at'])
        require(type(record['possibly_incurred_usage']) is bool and type(record.get('cancel_requested', False)) is bool, 'Invalid attempt flag.')
        if record['previous_attempt_id'] is not None:
            identifier(record['previous_attempt_id'])
        for field, maximum in [('reported_model', 200), ('error_category', 100), ('error_message', 1000), ('output_hash', 64)]:
            optional_text(record.get(field), maximum)
        if 'latency_ms' in record:
            number(record['latency_ms'], 10**9)
        if 'timeout_seconds' in record:
            number(record['timeout_seconds'], 60)
        output = record['output']
        require(output is None or isinstance(output, str) and len(output) <= 100000, 'Invalid output.')
        if output is not None:
            require(record.get('output_hash') == digest(output), 'Output checksum mismatch.')
        if trial['status'] == 'succeeded':
            require(isinstance(output, str) and bool(output.strip()), 'Successful attempt requires text.')
            require(not record.get('cancel_requested', False), 'Cancelled attempts cannot be successful.')
        usage = record['usage']
        if usage is not None:
            keys(usage, {'input_tokens', 'output_tokens', 'total_tokens'}, {'input_tokens', 'output_tokens', 'total_tokens'})
            require(all(type(n) is int and 0 <= n <= 10000000 for n in usage.values()) and usage['total_tokens'] == usage['input_tokens'] + usage['output_tokens'], 'Invalid usage counts.')
        require(record['cost_usd'] is None, 'Cost estimates are not supported in this schema version.')
        metadata = record.get('provider_metadata')
        if metadata is not None:
            keys(metadata, {'provenance', 'total_duration', 'load_duration', 'prompt_eval_duration', 'eval_duration', 'model_digest', 'model_details'})
            optional_text(metadata.get('provenance'), 100)
            optional_text(metadata.get('model_digest'), 64)
            for field in ('total_duration', 'load_duration', 'prompt_eval_duration', 'eval_duration'):
                if field in metadata:
                    require(type(metadata[field]) is int, 'Invalid provider duration.')
                    number(metadata[field], 10**15)
            # No arbitrary nested provider fields, credentials, URLs or executable artifacts.
            if 'model_details' in metadata:
                keys(metadata['model_details'], {'parent_model', 'format', 'family', 'families', 'parameter_size', 'quantization_level', 'context_length', 'embedding_length'})
                details = metadata['model_details']
                for field in ('parent_model', 'format', 'family', 'parameter_size', 'quantization_level'):
                    optional_text(details.get(field), 200)
                for field in ('context_length', 'embedding_length'):
                    if field in details:
                        require(type(details[field]) is int, 'Invalid model details.')
                        number(details[field], 10**9)
                if details.get('families') is not None:
                    require(isinstance(details['families'], list) and len(details['families']) <= 30, 'Invalid model families.')
                    for family in details['families']:
                        require(isinstance(family, str) and len(family) <= 100, 'Invalid model family.')
        trial_map[trial['id']] = trial
    for trial in trial_map.values():
        previous = trial['data']['previous_attempt_id']
        if trial['attempt'] == 1:
            require(previous is None, 'First attempt must not have a predecessor.')
        else:
            prior = trial_map.get(previous)
            require(prior is not None and all(prior[k] == trial[k] for k in ['case_id', 'config_id', 'repetition']) and prior['attempt'] == trial['attempt'] - 1, 'Invalid retry lineage.')
    require(isinstance(body['assignments'], list) and len(body['assignments']) <= 150, 'Invalid comparison count.')
    assignment_ids, pair_slots, ordinals = set(), set(), set()
    for item in body['assignments']:
        keys(item, ASSIGNMENT_FIELDS | {'revision_history'}, ASSIGNMENT_FIELDS)
        identifier(item['id'])
        require(item['id'] not in assignment_ids and item['experiment_id'] == body['source_id'], 'Duplicate or foreign assignment.')
        require(type(item['ordinal']) is int and item['ordinal'] > 0 and item['ordinal'] not in ordinals, 'Invalid comparison order.')
        assignment_ids.add(item['id']); ordinals.add(item['ordinal'])
        case = item['case_data']
        keys(case, set(next(iter(case_map.values()))) | {'responses', 'repetition', 'trial_ids', 'hash'})
        original = case_map.get(case['id'])
        require(original is not None and all(case.get(k) == v for k, v in original.items()) and case['hash'] == digest(original), 'Assignment case mismatch.')
        require(set(case['responses']) == set(config_map) and {item['a_key'], item['b_key']} == set(config_map), 'Invalid response mapping.')
        require(isinstance(case['trial_ids'], list) and len(case['trial_ids']) == 2 and len(set(case['trial_ids'])) == 2, 'Invalid candidate references.')
        pair = [trial_map.get(i) for i in case['trial_ids']]
        require(all(t is not None and t['case_id'] == case['id'] and t['repetition'] == case['repetition'] and t['status'] == 'succeeded' for t in pair), 'Dangling or invalid candidate attempt.')
        require({t['config_id'] for t in pair} == set(config_map) and all(case['responses'][t['config_id']] == t['data']['output'] for t in pair), 'Candidate output mismatch.')
        pair_slot = (case['id'], case['repetition'])
        require(pair_slot not in pair_slots, 'Duplicate comparison.')
        pair_slots.add(pair_slot)
        require(item['status'] in {'pending', 'submitted', 'abandoned'}, 'Invalid review state.')
        if item['draft'] is not None:
            DraftData.model_validate(item['draft'])
        if item['status'] == 'submitted':
            timestamp(item['submitted_at'])
            require(item['draft'] is None and item['receipt'] is not None, 'Submitted review state is incomplete.')
            history = item.get('revision_history', [])
            require(isinstance(history, list) and len(history) <= 9, 'Invalid revision history.')
            before_reveal = [record for record in history if not record.get('unblinded')]
            after_reveal = [record for record in history if record.get('unblinded')]
            require(history == [*before_reveal, *after_reveal] and (not after_reveal or data['status'] == 'finalized'),
                    'Invalid revision visibility order.')
            current = {key: item[key] for key in ('review', 'payload_hash', 'submitted_at')}
            previous = None
            for record in [*before_reveal, current, *after_reveal]:
                fields = {'review', 'payload_hash', 'submitted_at'}
                if record is not current:
                    fields.add('correction_reason')
                if record in after_reveal:
                    require(record['unblinded'] is True, 'Invalid post-reveal revision.')
                    fields.add('unblinded')
                keys(record, fields, fields)
                if record is not current:
                    optional_text(record['correction_reason'], 1000)
                    require(bool(record['correction_reason'] and record['correction_reason'].strip()), 'Invalid correction reason.')
                timestamp(record['submitted_at'])
                submitted = datetime.fromisoformat(record['submitted_at'])
                require(previous is None or submitted >= previous, 'Out-of-order review revisions.')
                if record in after_reveal:
                    require(submitted >= datetime.fromisoformat(data['finalized_at']), 'Post-reveal revision predates finalization.')
                previous = submitted
                review = Submission.model_validate(record['review'])
                require(record['payload_hash'] == digest(review.model_dump()), 'Review checksum mismatch.')
                for evidence in review.evidence:
                    if evidence.kind == 'passage':
                        text = case['responses'][item['a_key'] if evidence.side == 'A' else item['b_key']]
                        require(text[evidence.start:evidence.end] == evidence.quote and evidence.end <= len(text), 'Evidence span mismatch.')
        else:
            require('revision_history' not in item, 'Unsubmitted assignment contains revisions.')
            require(item['review'] is None and item['submitted_at'] is None and item['payload_hash'] is None and item['receipt'] is None, 'Unsubmitted assignment contains submitted state.')
        if item['receipt'] is not None:
            keys(item['receipt'], {'id', 'status', 'submitted_at'}, {'id', 'status', 'submitted_at'})
            require(item['receipt']['id'] == item['id'] and item['receipt']['status'] == item['status'], 'Receipt mismatch.')
            require(item['receipt']['submitted_at'] == item['submitted_at'], 'Receipt timestamp mismatch.')
        if data['status'] == 'finalized':
            require(item['status'] != 'pending', 'Finalized records cannot contain pending reviews.')
    scheduled = len(case_map) * snapshot['repetitions']
    if 'grades' in data:
        require(data['status'] == 'finalized' and digest(data['grades']) == digest(grade(grading_inputs(body['assignments']))),
                'Grader evidence does not match frozen case rules and outputs.')
    require(data.get('scheduled_pairs') == scheduled and data.get('pair_count') == len(body['assignments']) and data.get('missing_pairs') == scheduled - len(body['assignments']), 'Pair counts do not match records.')


def import_bundle(engine, body):
    try:
        validate_bundle(body)
    except (ValueError, KeyError, TypeError, AttributeError, ValidationError):
        raise HTTPException(422, 'Invalid portable evidence: check schema, hashes, references, review spans and closed attempt states.') from None
    identifier = 'import-' + digest(body['source_id'])[:32]
    with transaction(engine) as connection:
        existing = connection.execute(select(experiments.c.data).where(experiments.c.id == identifier)).scalar_one_or_none()
        if existing:
            if existing.get('import_hash') != body['content_hash']:
                raise HTTPException(409, 'This source ID was already imported with different content.')
        else:
            data = deepcopy(body['experiment'])
            # Open imported studies become read-only archives; revealed mappings cannot be made blind again.
            if data['status'] == 'open':
                data['status'] = 'finalized'
                data['finalized_at'] = now()
            data.setdefault('grades', grade(grading_inputs(body['assignments'])))
            data.update(imported=True, source_id=body['source_id'], import_hash=body['content_hash'], imported_at=now(),
                        reviewer_key=secrets.token_urlsafe(32), cancel_requested=True)
            for kind in ('dataset', 'rubric'):
                version = data['snapshot'][kind]
                old = connection.execute(select(versions).where(versions.c.id == version['id'])).mappings().first()
                if old and dict(old) != version:
                    raise HTTPException(409, 'An immutable version ID conflicts with existing content.')
                if not old:
                    connection.execute(versions.insert().values(**version))
            connection.execute(experiments.insert().values(id=identifier, data=data))
            trial_ids = {t['id']: 'restored-' + digest([identifier, t['id']])[:40] for t in body['trials']}
            for trial in body['trials']:
                item = deepcopy(trial)
                item['id'], item['experiment_id'] = trial_ids[item['id']], identifier
                if item['data']['previous_attempt_id']:
                    item['data']['previous_attempt_id'] = trial_ids[item['data']['previous_attempt_id']]
                connection.execute(trials.insert().values(**item))
            for assignment in body['assignments']:
                item = deepcopy(assignment)
                history = item.pop('revision_history', [])
                item['id'], item['experiment_id'] = 'restored-' + digest([identifier, item['id']])[:40], identifier
                item['case_data']['trial_ids'] = [trial_ids[t] for t in item['case_data']['trial_ids']]
                if item['receipt']:
                    item['receipt']['id'] = item['id']
                if item['status'] == 'pending':
                    item['status'] = 'abandoned'
                connection.execute(assignments.insert().values(**item))
                for revision, record in enumerate(history, start=1):
                    connection.execute(review_revisions.insert().values(assignment_id=item['id'], revision=revision, data=record))
    return get_experiment(engine, identifier)
