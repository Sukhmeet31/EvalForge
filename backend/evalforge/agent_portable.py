"""Strict, inert agent evidence bundles. Binary contents are never imported."""
from copy import deepcopy
import json
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import AwareDatetime, Field, StrictBool, ValidationError
from sqlalchemy import select

from . import agent_actions, agent_runs
from .agent_schemas import AgentConfiguration, AgentLimits
from .agent_runner import ARTIFACTS
from .database import agent_runs as studies, agent_trials, transaction
from .run_schemas import Identifier, Label, StrictModel
from .seed import digest

Hash = Annotated[str, Field(pattern=r'^[a-f0-9]{64}$')]
Measurement = Annotated[float, Field(ge=0, le=10**12, allow_inf_nan=False)]


class PackageFile(StrictModel):
    path: str = Field(min_length=1, max_length=200, pattern=r'^[A-Za-z0-9_./-]+$')
    sha256: Hash
    size: int = Field(strict=True, ge=0, le=100000)


class TaskSnapshot(StrictModel):
    id: Identifier
    title: Label
    family: Literal['terminal', 'browser']
    category: Label
    version: Label
    verifier_version: Label
    artifacts: list[Literal['outcome.json', 'final.png']] = Field(max_length=2)
    instruction: str = Field(min_length=1, max_length=16000)
    manifest: list[PackageFile] = Field(min_length=1, max_length=100)
    provenance: Label
    harness_version: Label
    runtime_hash: Hash | None = None
    hash: Hash


class Snapshot(StrictModel):
    tasks: list[TaskSnapshot] = Field(min_length=1, max_length=10)
    configurations: list[AgentConfiguration] = Field(min_length=2, max_length=2)
    repetitions: int = Field(strict=True, ge=1, le=3)
    limits: AgentLimits
    environment: dict[str, str | None] = Field(max_length=10)


class RunRecord(StrictModel):
    title: Label
    created_at: AwareDatetime
    snapshot: Snapshot
    snapshot_hash: Hash
    provenance: Literal['scripted', 'local_ollama']


class Artifact(StrictModel):
    name: Literal['outcome.json', 'final.png']
    size: int = Field(strict=True, ge=0, le=1048576)
    sha256: Hash
    media_type: Literal['application/json', 'image/png']
    available: Literal[False] = False


class Verification(StrictModel):
    passed: StrictBool
    checks: dict[str, StrictBool] = Field(min_length=1, max_length=30)
    version: Label


class Observation(StrictModel):
    text: str = Field(max_length=16000)
    exit_code: int = Field(strict=True, ge=-255, le=255)
    truncated: StrictBool
    elapsed_ms: Measurement | None = None


class TraceStep(StrictModel):
    step: int = Field(strict=True, ge=1, le=40)
    action: dict = Field(max_length=3)
    observation: Observation


class Usage(StrictModel):
    input_tokens: int = Field(strict=True, ge=0, le=10000000)
    output_tokens: int = Field(strict=True, ge=0, le=163840)
    total_tokens: int = Field(strict=True, ge=0, le=10163840)


class Isolation(StrictModel):
    network: Literal['none']
    user: Literal['1000']
    read_only: Literal[True]
    host_mounts: Literal[False]
    memory_bytes: int = Field(strict=True, gt=0, le=2147483648)
    cpus: float = Field(gt=0, le=1, allow_inf_nan=False)
    pids: int = Field(strict=True, gt=0, le=256)
    image_id: str = Field(min_length=1, max_length=100)


class Runtime(StrictModel):
    harbor: Label | None = None
    python: Label | None = None
    platform: Label | None = None
    harness: Label | None = None
    isolation: Isolation | None = None


class AttemptData(StrictModel):
    created_at: AwareDatetime
    started_at: AwareDatetime | None
    finished_at: AwareDatetime
    previous_attempt_id: Identifier | None
    cancel_requested: StrictBool
    verification: Verification | None
    trace: list[TraceStep] = Field(max_length=40)
    artifacts: list[Artifact] = Field(max_length=2)
    usage: Usage | None
    cost_usd: Literal[None]
    error_category: str | None = Field(max_length=100)
    error_message: str | None = Field(max_length=1000)
    runtime: Runtime
    possibly_incurred_usage: StrictBool
    elapsed_ms: Measurement | None
    provenance: Literal['scripted', 'local_ollama'] | None = None


class TrialRecord(StrictModel):
    id: Identifier
    run_id: Identifier
    task_id: Identifier
    config_id: Identifier
    repetition: int = Field(strict=True, ge=1, le=3)
    attempt: int = Field(strict=True, ge=1, le=120)
    status: Literal['succeeded', 'model_failed', 'infrastructure_error', 'cancelled', 'interrupted']
    data: AttemptData


class Bundle(StrictModel):
    schema_version: Literal['evalforge-agent-1']
    source_id: Identifier
    run: RunRecord
    trials: list[TrialRecord] = Field(min_length=1, max_length=120)
    artifact_contents: Literal['omitted']
    checksum: Hash


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(body):
    require(isinstance(body, dict), 'Expected an evidence object.')
    require(body.get('checksum') == digest({k: v for k, v in body.items() if k != 'checksum'}), 'Bundle checksum mismatch.')
    bundle = Bundle.model_validate(body)
    original = body['run']['snapshot']
    require(body['run']['snapshot_hash'] == digest(original), 'Snapshot checksum mismatch.')
    task_map = {t.id: t for t in bundle.run.snapshot.tasks}
    configs = bundle.run.snapshot.configurations
    require(len(task_map) == len(bundle.run.snapshot.tasks) and len({c.id for c in configs}) == 2, 'Duplicate immutable identifiers.')
    require(len({c.provider for c in configs}) == 1, 'Mixed provenance.')
    require(bundle.run.provenance == ('scripted' if configs[0].provider == 'scripted' else 'local_ollama'), 'Provenance mismatch.')
    for task in original['tasks']:
        require(task['hash'] == digest({k: v for k, v in task.items() if k != 'hash'}), 'Task checksum mismatch.')
        paths = [x['path'] for x in task['manifest']]
        require(len(paths) == len(set(paths)) and all(not p.startswith('/') and '..' not in p.split('/') for p in paths), 'Invalid package manifest paths.')
    require(all(isinstance(v, (str, type(None))) and (v is None or len(v) <= 200) for v in original['environment'].values()), 'Invalid environment fields.')
    limits = bundle.run.snapshot.limits
    require(len(bundle.trials) <= limits.max_attempts, 'Attempt budget exceeded.')
    by_id = {t.id: t for t in bundle.trials}
    raw_by_id = {t['id']: t for t in body['trials']}
    require(len(by_id) == len(bundle.trials), 'Duplicate attempts.')
    slots = set()
    for trial in bundle.trials:
        require(trial.run_id == bundle.source_id and trial.task_id in task_map and trial.config_id in {c.id for c in configs}, 'Dangling trial reference.')
        require(trial.repetition <= bundle.run.snapshot.repetitions, 'Invalid repetition.')
        slot = (trial.task_id, trial.config_id, trial.repetition, trial.attempt)
        require(slot not in slots, 'Duplicate attempt slot.')
        slots.add(slot)
        previous = by_id.get(trial.data.previous_attempt_id)
        require((trial.attempt == 1 and trial.data.previous_attempt_id is None) or
                (previous is not None and (previous.task_id, previous.config_id, previous.repetition, previous.attempt + 1) == slot), 'Invalid attempt lineage.')
        verification = trial.data.verification
        require((trial.status == 'succeeded') == (verification is not None), 'Invalid verification state.')
        if verification:
            require(not trial.data.cancel_requested and verification.version == task_map[trial.task_id].verifier_version and verification.passed == all(verification.checks.values()), 'Invalid verifier result.')
        require(len(trial.data.trace) <= limits.max_steps, 'Action budget exceeded.')
        raw_trace = raw_by_id[trial.id]['data']['trace']
        require(len(json.dumps(raw_trace).encode()) <= 1024 * 1024, 'Trace size exceeded.')
        for index, step in enumerate(trial.data.trace):
            require(step.step == index + 1, 'Invalid trajectory ordering.')
            agent_actions.validate_action(step.action, task_map[trial.task_id].family)
        if trial.data.usage:
            usage = trial.data.usage
            require(usage.total_tokens == usage.input_tokens + usage.output_tokens, 'Invalid usage totals.')
        names = [a.name for a in trial.data.artifacts]
        require(len(names) == len(set(names)) and set(names) <= set(task_map[trial.task_id].artifacts), 'Invalid artifacts.')
        for artifact in trial.data.artifacts:
            media = 'image/png' if artifact.name == 'final.png' else 'application/json'
            require(artifact.size <= ARTIFACTS[artifact.name] and artifact.media_type == media, 'Invalid artifact metadata.')
    scheduled = len(task_map) * 2 * bundle.run.snapshot.repetitions
    require(len({slot[:3] for slot in slots}) == scheduled, 'Missing scheduled attempt slots.')
    return bundle


def export_bundle(engine, identifier):
    run = agent_runs.get_run(engine, identifier)
    if any(t['status'] not in agent_runs.CLOSED for t in run['trials']):
        raise HTTPException(409, 'Finish or cancel all attempts before exporting.')
    record = {k: run[k] for k in ('title', 'created_at', 'snapshot', 'snapshot_hash', 'provenance')}
    rows = deepcopy(run['trials'])
    for trial in rows:
        for artifact in trial['data']['artifacts']:
            artifact['available'] = False
    body = {'schema_version': 'evalforge-agent-1', 'source_id': identifier, 'run': record,
            'trials': rows, 'artifact_contents': 'omitted'}
    return {**body, 'checksum': digest(body)}


def import_bundle(engine, body):
    try:
        bundle = validate(body)
    except (ValueError, TypeError, KeyError, ValidationError, RecursionError):
        raise HTTPException(422, 'Invalid agent evidence bundle; no records were imported.')
    identifier = 'import-' + digest(bundle.source_id)[:32]
    with transaction(engine) as connection:
        existing = connection.execute(select(studies.c.data).where(studies.c.id == identifier)).scalar_one_or_none()
        if existing is not None:
            if existing.get('import_checksum') != bundle.checksum:
                raise HTTPException(409, 'Conflicting evidence already exists for this source.')
        else:
            # Keep the exact immutable snapshot representation; timestamps outside it may normalize.
            record = bundle.run.model_dump(mode='json')
            record['snapshot'] = deepcopy(body['run']['snapshot'])
            record.update(imported=True, import_source_id=bundle.source_id, import_checksum=bundle.checksum,
                          cancel_requested=True, execution_started_at=None)
            connection.execute(studies.insert().values(id=identifier, data=record))
            mapping = {t.id: 'import-' + digest([bundle.source_id, t.id])[:32] for t in bundle.trials}
            for trial in bundle.trials:
                row = trial.model_dump(mode='json')
                row['id'], row['run_id'] = mapping[trial.id], identifier
                row['data']['previous_attempt_id'] = mapping.get(trial.data.previous_attempt_id)
                connection.execute(agent_trials.insert().values(**row))
    return agent_runs.get_run(engine, identifier)
