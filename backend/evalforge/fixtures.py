import json
from functools import lru_cache
from importlib.resources import files


def load_cases(name):
    return json.loads(files('evalforge').joinpath('data', name).read_text(encoding='utf-8'))


@lru_cache(maxsize=1)
def fixture_sets():
    return load_cases('cases.json'), load_cases('release-cases.json')
