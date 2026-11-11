import importlib
import importlib.util
import json

import pytest


def provider_module():
    assert importlib.util.find_spec('evalforge.providers') is not None, 'Provider adapter is missing'
    return importlib.import_module('evalforge.providers')


def test_request_omits_reference_answers_and_sets_output_bound():
    providers = provider_module()
    request = providers.request_body({'model': 'chosen-model', 'instructions': 'Be careful.', 'temperature': None, 'seed': 42, 'think': False, 'max_output_tokens': 128},
                                     {'prompt': 'Question', 'context': 'Context', 'reference': 'SECRET ANSWER'})
    assert request == {'model': 'chosen-model', 'system': 'Be careful.', 'prompt': 'Context:\nContext\n\nRequest:\nQuestion',
                       'options': {'num_predict': 128, 'seed': 42, 'num_ctx': 32768}, 'stream': False, 'think': False}
    assert 'SECRET ANSWER' not in json.dumps(request)


def test_response_records_actual_model_and_usage_without_invented_cost():
    result = provider_module().parse_response({'model': 'reported-model', 'done': True, 'done_reason': 'stop',
        'response': 'Answer 🧪', 'prompt_eval_count': 12, 'eval_count': 7, 'total_duration': 8000000})
    assert result.status == 'succeeded'
    assert result.output == 'Answer 🧪'
    assert result.reported_model == 'reported-model'
    assert result.usage['total_tokens'] == 19
    assert result.cost_usd is None


@pytest.mark.parametrize('body', [
    {}, {'done': False, 'response': 'Partial'},
    {'done': True, 'done_reason': 'length', 'response': 'Truncated'},
    {'done': True, 'done_reason': 'stop', 'response': '  '},
    {'done': True, 'response': None},
])
def test_unusable_provider_response_is_never_success(body):
    result = provider_module().parse_response(body)
    assert result.status in {'model_failed', 'infrastructure_error'}


def test_timeout_is_sanitized_and_does_not_retry(monkeypatch):
    providers = provider_module()
    calls = []
    def timeout(*args):
        calls.append(args)
        raise TimeoutError('test-sensitive-token must not leak')
    monkeypatch.setattr(providers, 'local_inventory', lambda: {'available': True, 'models': [{'name': 'chosen-model', 'digest': 'a' * 64, 'local': True}], 'message': ''})
    monkeypatch.setattr(providers, 'post_response', timeout)
    result = providers.execute({'provider': 'ollama', 'model': 'chosen-model', 'model_digest': 'a' * 64, 'instructions': '', 'max_output_tokens': 128}, {'prompt': 'Question', 'context': ''}, 1)
    assert len(calls) == 1
    assert result.status == 'infrastructure_error'
    assert result.possibly_incurred_usage is True
    assert 'test-sensitive-token' not in json.dumps(result.as_dict())


def test_fixture_requires_exact_known_case_content():
    result = provider_module().execute({'provider': 'fixture', 'model': 'precise'}, {'id': 'case-001', 'prompt': 'Changed input', 'context': ''}, 1)
    assert result.status == 'infrastructure_error'
    assert result.output is None


def test_cloud_or_changed_model_is_rejected_before_generation(monkeypatch):
    providers = provider_module()
    monkeypatch.setattr(providers, 'local_inventory', lambda: {'available': True, 'models': [{'name': 'alias', 'digest': 'b' * 64, 'local': False}], 'message': ''})
    calls = []
    monkeypatch.setattr(providers, 'post_response', lambda *a: calls.append(a))
    result = providers.execute({'provider': 'ollama', 'model': 'alias', 'model_digest': 'a' * 64}, {'prompt': 'Private prompt', 'context': ''}, 1)
    assert result.status == 'infrastructure_error'
    assert calls == []
