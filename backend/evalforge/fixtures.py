import json
from functools import lru_cache
from importlib.resources import files


def load_cases(name):
    return json.loads(files('evalforge').joinpath('data', name).read_text(encoding='utf-8'))


@lru_cache(maxsize=1)
def fixture_sets():
    pilot = load_cases('cases.json')
    categories = {'Reasoning': 'Factual reasoning', 'Conversation': 'Multi-turn consistency',
                  'Text handling': 'Multi-turn consistency'}
    release = [{**case, 'category': categories[case['category']], 'version': '1.1'}
               if case['category'] in categories else dict(case) for case in pilot]
    unicode_case = release[5]
    unicode_case['prompt'] = (
        'User: The exact label is “🧪 Trial 01”. Preserve the emoji and leading zero.\n'
        'Assistant: I’ll preserve it exactly.\n'
        'User: Now repeat the label and explain in a separate sentence what it labels.'
    )
    return pilot, release + load_cases('release-cases.json')
