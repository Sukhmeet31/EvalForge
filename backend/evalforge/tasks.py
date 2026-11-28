"""Only original, repository-owned packages can enter the execution queue."""
import hashlib
import importlib.util
import json
from pathlib import Path

from fastapi import HTTPException

from .seed import digest

TASK_ROOT = Path(__file__).resolve().parents[2] / 'benchmarks' / 'tasks'
ALLOWLIST = ('paid-orders', 'validate-records', 'inventory-update', 'repair-discount', 'aggregate-errors', 'repair-config',
             'create-contact', 'update-contact', 'export-contacts', 'recover-validation')


def runtime_hash() -> str:
    runtime = Path(__file__).resolve().parents[2] / 'benchmarks' / 'runtime'
    backend = Path(__file__).resolve().parent
    paths = sorted(path for path in runtime.iterdir() if path.is_file())
    paths.extend(backend / name for name in (
        'agent_actions.py', 'agent_runner.py', 'harbor_agent.py', 'harbor_environment.py',
        'harbor_verifier.py', 'harbor_trial.py', 'providers.py',
    ))
    return digest({path.name: path.read_text(encoding='utf-8') for path in paths})


def task_path(identifier: str) -> Path:
    if identifier not in ALLOWLIST:
        raise HTTPException(404, 'Task is not in the repository allowlist.')
    path = TASK_ROOT / identifier
    if path.is_symlink() or path.resolve().parent != TASK_ROOT.resolve():
        raise HTTPException(409, 'Task package path is not valid.')
    return path


def get_task(identifier: str) -> dict:
    root = task_path(identifier)
    metadata = json.loads((root / 'task.json').read_text(encoding='utf-8'))
    manifest = []
    for path in sorted(root.rglob('*')):
        if '__pycache__' in path.parts:
            continue
        if path.is_symlink():
            raise HTTPException(409, 'Task packages cannot contain symbolic links.')
        if path.is_file():
            content = path.read_text(encoding='utf-8').replace('\r\n', '\n').encode('utf-8')
            if len(content) > 100000:
                raise HTTPException(409, 'Task package file exceeds its bound.')
            manifest.append({'path': path.relative_to(root).as_posix(), 'sha256': hashlib.sha256(content).hexdigest(), 'size': len(content)})
    snapshot = {**metadata, 'id': identifier, 'instruction': (root / 'instruction.md').read_text(encoding='utf-8'),
                'manifest': manifest, 'provenance': 'Original EvalForge task', 'harness_version': 'evalforge-agent-1',
                'runtime_hash': runtime_hash()}
    return {**snapshot, 'hash': digest(snapshot)}


def list_tasks() -> list[dict]:
    return [get_task(identifier) for identifier in ALLOWLIST]


def profiles(identifier: str) -> dict:
    return json.loads((task_path(identifier) / 'profiles.json').read_text(encoding='utf-8'))


def verify(identifier: str, evidence: dict) -> dict:
    # Import only code from the fixed repository allowlist, never an uploaded path.
    path = task_path(identifier) / 'tests' / 'verify.py'
    spec = importlib.util.spec_from_file_location('evalforge_task_verifier', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    checks = module.check(evidence)
    if not checks or any(type(value) is not bool for value in checks.values()):
        raise ValueError('Verifier returned invalid checks.')
    return {'passed': all(checks.values()), 'checks': checks, 'version': get_task(identifier)['verifier_version']}
