"""Real container gate; these tests never substitute a fake environment."""
import os
import json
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
