"""Bounded observable action protocol; no hidden reasoning or host execution."""
import json
from urllib.parse import urlsplit

TARGET_ORIGIN = 'http://127.0.0.1:8000'
TRACE_BYTES = 192 * 1024


def validate_action(action, family):
    if not isinstance(action, dict):
        raise ValueError('Action must be an object.')
    kind = action.get('type')
    fields = {'finish': set(), 'observe': set(), 'terminal': {'command'}, 'navigate': {'url'},
              'click': {'label'}, 'fill': {'label', 'value'}}
    allowed = {'finish', 'terminal'} if family == 'terminal' else {'finish', 'observe', 'navigate', 'click', 'fill'}
    if not isinstance(kind, str) or kind not in allowed or set(action) != fields[kind] | {'type'}:
        raise ValueError('Unsupported action or fields.')
    for key in fields[kind]:
        limit = 8192 if key == 'command' else 2000 if key in {'value', 'url'} else 160
        if not isinstance(action[key], str) or len(action[key]) > limit or (key != 'value' and not action[key].strip()) or '\0' in action[key]:
            raise ValueError('Action text is invalid or exceeds its bound.')
    if kind == 'navigate':
        url = urlsplit(action['url'])
        if url.scheme != 'http' or url.netloc != '127.0.0.1:8000' or url.username or url.password:
            raise ValueError('Navigation is restricted to the bundled target.')
    return action


def observation(text, exit_code):
    encoded = text.encode('utf-8', errors='replace')
    return {'text': encoded[:16000].decode('utf-8', errors='ignore'), 'exit_code': exit_code, 'truncated': len(encoded) > 16000}


def append_trace(trace, action, result, max_steps):
    entry = {'step': len(trace) + 1, 'action': action, 'observation': result}
    if len(trace) >= max_steps or len(json.dumps([*trace, entry]).encode()) > TRACE_BYTES:
        raise ValueError('Action or trace budget exhausted.')
    trace.append(entry)


def model_prompt(task, trace):
    tools = 'terminal(command): shell command in /workspace' if task['family'] == 'terminal' else 'navigate(url), observe(), click(label): exact button/link name, fill(label,value): exact form label'
    return ('Perform the task using only these actions: ' + tools + '. Finish with {"type":"finish"}. '
            'Return exactly one JSON object with type and the listed fields. Do not include reasoning, prose, markdown, or extra fields.\n'
            'Task:\n' + task['instruction'] + '\nObservable actions so far:\n' + json.dumps(trace, ensure_ascii=True))
