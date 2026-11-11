"""Explicit fixture execution and a local-only, non-streaming Ollama adapter."""
import json
import sys
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from importlib.resources import files


@dataclass
class ProviderResult:
    status: str
    output: str | None = None
    reported_model: str | None = None
    usage: dict | None = None
    cost_usd: float | None = None
    error_category: str | None = None
    error_message: str | None = None
    possibly_incurred_usage: bool = False
    provider_metadata: dict | None = None

    def as_dict(self):
        return asdict(self)


def failure(category, message, possibly=False, output=None, status='infrastructure_error'):
    return ProviderResult(status=status, output=output, error_category=category, error_message=message,
                          possibly_incurred_usage=possibly)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def local_request(path, body=None, timeout=3):
    # A fixed loopback origin, no proxy and no redirects: model text never selects a host.
    request = urllib.request.Request('http://127.0.0.1:11434' + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Content-Type': 'application/json'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=timeout) as response:
        data = response.read(1_048_577)
    if len(data) > 1_048_576:
        raise ValueError('Provider response exceeds the response limit.')
    return json.loads(data)


def local_inventory():
    try:
        body = local_request('/api/tags')
        entries = body['models']
        if not isinstance(entries, list):
            raise ValueError('Invalid inventory')
        models = []
        for item in entries[:200]:
            name, fingerprint = item.get('name'), item.get('digest')
            if not isinstance(name, str) or not isinstance(fingerprint, str):
                continue
            local = not (item.get('remote_host') or item.get('remote_model') or ':cloud' in name.lower())
            local = local and item.get('details', {}).get('format') == 'gguf'
            models.append({'name': name, 'digest': fingerprint, 'local': bool(local), 'size': item.get('size'),
                           'details': item.get('details', {})})
        return {'available': True, 'models': models,
                'message': 'Local models ready.' if any(m['local'] for m in models) else 'Ollama is running, but no installed local GGUF models are available. Cloud models are excluded.'}
    except Exception:
        return {'available': False, 'models': [], 'message': 'Ollama is unavailable at 127.0.0.1:11434. Start Ollama and install a local model.'}


def ready_model(config, inventory=None):
    inventory = inventory if inventory is not None else local_inventory()
    return next((item for item in inventory['models'] if item['local'] and item['name'] == config['model']
                 and item['digest'] == config.get('model_digest')), None)


def request_body(config, case):
    options = {'num_predict': config['max_output_tokens'], 'seed': config.get('seed', 42), 'num_ctx': 32768}
    if config.get('temperature') is not None:
        options['temperature'] = config['temperature']
    return {'model': config['model'], 'system': config.get('instructions', ''),
            'prompt': f"Context:\n{case.get('context', '')}\n\nRequest:\n{case['prompt']}",
            'options': options, 'stream': False, 'think': config.get('think', False)}


def parse_response(body):
    if not isinstance(body, dict):
        return failure('invalid_response', 'Ollama returned an invalid response.', True)
    text = body.get('response')
    if not isinstance(text, str) or not text.strip() or len(text) > 100000:
        return failure('empty_or_invalid_output', 'No usable text response was returned.', True, status='model_failed')
    if body.get('done') is not True or body.get('done_reason') != 'stop':
        return failure('incomplete_output', 'Generation did not finish normally; partial text is excluded from review.', True,
                       output=text, status='model_failed')
    input_count, output_count = body.get('prompt_eval_count'), body.get('eval_count')
    usage = None
    if all(type(value) is int and value >= 0 for value in (input_count, output_count)):
        usage = {'input_tokens': input_count, 'output_tokens': output_count, 'total_tokens': input_count + output_count}
    metadata = {k: body[k] for k in ('total_duration', 'load_duration', 'prompt_eval_duration', 'eval_duration')
                if type(body.get(k)) is int and body[k] >= 0}
    return ProviderResult(status='succeeded', output=text, reported_model=body.get('model') if isinstance(body.get('model'), str) else None,
                          usage=usage, provider_metadata=metadata)


def post_response(body, timeout):
    return local_request('/api/generate', body, timeout)


def execute(config, case, timeout_seconds):
    if config['provider'] == 'fixture':
        cases = json.loads(files('evalforge').joinpath('data/cases.json').read_text(encoding='utf-8'))
        original = next((c for c in cases if c['id'] == case['id'] and c['prompt'] == case['prompt'] and c['context'] == case['context']), None)
        if original is None:
            return failure('fixture_unavailable', 'This modified case has no authored fixture. Select a local model to evaluate it.')
        return ProviderResult(status='succeeded', output=original['responses']['fixture-' + config['model']],
                              provider_metadata={'provenance': 'authored_fixtures'})
    if config['provider'] != 'ollama':
        return failure('unsupported_provider', 'Unsupported provider.')
    model = ready_model(config)
    if model is None:
        return failure('local_model_unavailable', 'The selected local model or digest is unavailable. Cloud models and changed weights are excluded.')
    try:
        result = parse_response(post_response(request_body(config, case), timeout_seconds))
        result.provider_metadata = {**(result.provider_metadata or {}), 'model_digest': model['digest'], 'model_details': model.get('details', {})}
        return result
    except (TimeoutError, urllib.error.URLError):
        return failure('connection_or_timeout', 'The local model request failed or timed out; generation may have started.', True)
    except Exception:
        return failure('invalid_response', 'The local model returned an invalid or oversized response.', True)


if __name__ == '__main__':
    payload = json.load(sys.stdin)
    result = execute(payload['config'], payload['case'], payload['timeout_seconds'])
    print(json.dumps(result.as_dict(), ensure_ascii=True))
