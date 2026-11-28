import json

import pytest

from evalforge import agent_actions, agent_runner, tasks


@pytest.mark.parametrize('action,family', [
    ({'type': 'terminal', 'command': 'echo hello'}, 'terminal'),
    ({'type': 'navigate', 'url': 'http://127.0.0.1:8000/'}, 'browser'),
    ({'type': 'fill', 'label': 'Name', 'value': 'Asha Rao'}, 'browser'),
    ({'type': 'finish'}, 'browser'),
])
def test_valid_actions_keep_their_meaning(action, family):
    assert agent_actions.validate_action(action, family) == action


@pytest.mark.parametrize('action,family', [
    ({'type': 'terminal', 'command': 'echo hello'}, 'browser'),
    ({'type': 'evaluate', 'script': 'fetch("https://example.com")'}, 'browser'),
    ({'type': 'navigate', 'url': 'http://127.0.0.1:8000.evil.test/'}, 'browser'),
    ({'type': 'navigate', 'url': 'http://user@127.0.0.1:8000/'}, 'browser'),
    ({'type': 'navigate', 'url': 'file:///etc/passwd'}, 'browser'),
    ({'type': 'navigate', 'url': 'http://127.0.0.1:11434/'}, 'browser'),
    ({'type': 'click', 'label': 'Save', 'javascript': '1'}, 'browser'),
    ({'type': 'terminal', 'command': 'x' * 8193}, 'terminal'),
    ({'type': []}, 'terminal'),
])
def test_actions_cannot_cross_tool_or_target_boundaries(action, family):
    with pytest.raises(ValueError):
        agent_actions.validate_action(action, family)


def test_observation_and_trace_are_bounded_without_inventing_full_output():
    value = agent_actions.observation('é' * 20000, 0)
    assert len(value['text'].encode()) <= 16000
    assert value['truncated'] is True
    trace = []
    for index in range(2):
        agent_actions.append_trace(trace, {'type': 'observe'}, value, max_steps=2)
    with pytest.raises(ValueError):
        agent_actions.append_trace(trace, {'type': 'observe'}, value, max_steps=2)
    assert len(trace) == 2


def test_model_prompt_contains_instruction_and_observations_without_reference_material():
    task = tasks.get_task('paid-orders')
    prompt = agent_actions.model_prompt(task, [{'action': {'type': 'terminal', 'command': 'ls'}, 'observation': {'text': 'orders.json'}}])
    assert task['instruction'] in prompt and 'orders.json' in prompt
    assert '3450' not in prompt and 'reference' not in prompt
    assert 'manifest' not in prompt and 'verify.py' not in prompt


def test_artifact_reader_rejects_oversize_missing_and_outside_files(tmp_path):
    (tmp_path / 'outcome.json').write_text('{"passed":true}')
    artifact = agent_runner.read_artifact(tmp_path, 'outcome.json', 100)
    assert artifact['size'] == 15 and len(artifact['sha256']) == 64
    with pytest.raises(ValueError):
        agent_runner.read_artifact(tmp_path, '../other.json', 100)
    with pytest.raises(ValueError):
        agent_runner.read_artifact(tmp_path, 'outcome.json', 10)
    with pytest.raises(ValueError):
        agent_runner.read_artifact(tmp_path, 'missing.json', 100)


def test_missing_runtime_is_unavailable_not_a_simulated_success(monkeypatch):
    monkeypatch.setattr(agent_runner.platform, 'system', lambda: 'Windows')
    result = agent_runner.capabilities()
    assert result['available'] is False
    assert result['code'] == 'linux_worker_required'


def test_container_policy_rejects_host_mounts_network_and_missing_limits():
    good = {'Config': {'User': '1000'}, 'Image': 'sha256:abc', 'Mounts': [], 'HostConfig': {
        'NetworkMode': 'none', 'ReadonlyRootfs': True, 'Privileged': False, 'CapDrop': ['ALL'],
        'SecurityOpt': ['no-new-privileges:true'], 'Memory': 2147483648, 'NanoCpus': 1000000000,
        'PidsLimit': 256, 'Tmpfs': {'/workspace': 'size=67108864', '/tmp': 'size=134217728'}}}
    assert agent_runner.validate_isolation(good)['network'] == 'none'
    for field, bad in [('NetworkMode', 'host'), ('Privileged', True), ('ReadonlyRootfs', False), ('Memory', 0), ('PidsLimit', 0)]:
        changed = json.loads(json.dumps(good))
        changed['HostConfig'][field] = bad
        with pytest.raises(ValueError):
            agent_runner.validate_isolation(changed)
    good['Mounts'] = [{'Type': 'bind', 'Source': '/home/me', 'Destination': '/data'}]
    with pytest.raises(ValueError):
        agent_runner.validate_isolation(good)


def test_child_identity_never_matches_an_unrelated_or_reused_process(tmp_path):
    record = {'pid': 234, 'started': '12345'}
    command = ['/usr/bin/python', '-m', 'evalforge.harbor_trial', str(tmp_path.resolve())]
    assert agent_runner.matches_child(record, command, '12345', tmp_path)
    assert not agent_runner.matches_child(record, ['/usr/bin/python', '-m', 'other.task', str(tmp_path)], '12345', tmp_path)
    assert not agent_runner.matches_child(record, command, '99999', tmp_path)
    assert not agent_runner.matches_child(record, command, '12345', tmp_path / 'different-attempt')


def test_cleanup_failure_cannot_be_reported_as_success(monkeypatch):
    import subprocess
    monkeypatch.setattr(agent_runner.platform, 'system', lambda: 'Linux')
    def unavailable(*args, **kwargs):
        raise subprocess.TimeoutExpired('docker', 10)
    monkeypatch.setattr(agent_runner.subprocess, 'run', unavailable)
    with pytest.raises(RuntimeError, match='cleanup'):
        agent_runner.cleanup('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa')
