"""Real container gate; these tests never substitute a fake environment."""
import os
import json
import subprocess
from uuid import uuid4

import pytest

from evalforge import agent_runner, tasks

pytestmark = pytest.mark.skipif(os.environ.get('EVALFORGE_SANDBOX_TESTS') != '1', reason='Requires explicitly enabled Linux/Docker worker')


def claim(task_id, profile):
    return {'id': str(uuid4()), 'task': tasks.get_task(task_id),
            'config': {'provider': 'scripted', 'model': profile, 'instructions': '', 'max_output_tokens': 256},
            'limits': {'max_steps': 20, 'tool_timeout_seconds': 15, 'agent_timeout_seconds': 120}}


@pytest.mark.parametrize('task_id', ['paid-orders', 'create-contact'])
@pytest.mark.parametrize('profile,passed', [('reference', True), ('alternative', True), ('incorrect', False)])
def test_real_harbor_trials_verify_outcomes(tmp_path, task_id, profile, passed):
    result = agent_runner.execute_attempt(claim(task_id, profile), tmp_path, lambda: False)
    errors = [json.loads(path.read_text()).get('exception_info') for path in tmp_path.glob('harbor/*/result*.json')]
    assert result['status'] == 'succeeded', {'result': result, 'harbor_errors': errors}
    assert result['verification']['passed'] is passed
    assert result['trace'] and result['artifacts']
    assert result['runtime']['isolation']['network'] == 'none'
    assert result['runtime']['isolation']['user'] == '1000'
    assert result['provenance'] == 'scripted'


def test_changed_task_snapshot_is_infrastructure_failure_without_execution(tmp_path):
    request = claim('paid-orders', 'reference')
    request['task']['hash'] = '0' * 64
    result = agent_runner.execute_attempt(request, tmp_path, lambda: False)
    assert result['status'] == 'infrastructure_error'
    assert result['verification'] is None and result['trace'] == []


def test_real_worker_persists_then_exports_inert_evidence_after_restart(tmp_path):
    from evalforge import agent_runs, agent_worker, agent_portable
    from evalforge.agent_schemas import AgentRunCreate
    from evalforge.database import open_database
    url = f'sqlite:///{tmp_path / "worker.db"}'
    engine = open_database(url)
    body = AgentRunCreate(title='Real worker persistence', task_ids=['paid-orders'], request_id='real-worker',
        configurations=[{'id': p, 'name': p, 'provider': 'scripted', 'model': p} for p in ('reference', 'incorrect')])
    record = agent_runs.create_run(engine, body)
    assert agent_worker.work_once(engine)
    assert agent_worker.work_once(engine)
    engine.dispose()
    restarted = open_database(url)
    restored = agent_runs.get_run(restarted, record['id'])
    assert restored['metrics']['valid_verifications'] == 2
    assert restored['metrics']['passed'] == 1
    bundle = agent_portable.export_bundle(restarted, record['id'])
    agent_portable.validate(bundle)
    (tmp_path / 'portable-evidence.json').write_text(json.dumps(bundle, indent=2))
    imported = agent_portable.import_bundle(restarted, bundle)
    assert imported['status'] == 'archived'
    assert imported['metrics'] == restored['metrics']
    assert not agent_worker.work_once(restarted)
    restarted.dispose()


def test_container_removed_during_setup_is_infrastructure_failure(tmp_path):
    import threading
    import time
    request = claim('paid-orders', 'reference')
    removed = threading.Event()
    stop = threading.Event()
    def disrupt():
        while not stop.wait(0.05):
            listed = subprocess.run(['docker', 'ps', '-q', '--filter', 'label=evalforge.attempt=' + request['id']], capture_output=True, text=True, timeout=5)
            if listed.stdout.strip():
                agent_runner.cleanup(request['id'])
                removed.set()
                return
    thread = threading.Thread(target=disrupt, daemon=True)
    thread.start()
    try:
        result = agent_runner.execute_attempt(request, tmp_path, lambda: False)
    finally:
        stop.set()
        thread.join(timeout=20)
    assert removed.is_set()
    assert result['status'] == 'infrastructure_error'
    assert result['verification'] is None
