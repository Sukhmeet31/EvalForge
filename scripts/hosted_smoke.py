"""Exercise the isolated CI container through its authenticated HTTP API."""

import json
import sys
import time
from urllib.request import Request, urlopen

ORIGIN = 'https://evalforge.example.test'
BASE_URL = 'http://127.0.0.1:8011'
OWNER_KEY = 'ci-fixture-key-for-ephemeral-container-only'


def request(path, *, cookie='', body=None):
    headers = {'Host': 'evalforge.example.test', 'Origin': ORIGIN, 'Cookie': cookie}
    payload = None
    if body is not None:
        headers['Content-Type'] = 'application/json'
        payload = json.dumps(body).encode()
    with urlopen(Request(BASE_URL + path, data=payload, headers=headers), timeout=5) as response:
        return json.load(response), response.headers


def owner_session():
    login, headers = request('/api/session', body={'key': OWNER_KEY})
    assert login['role'] == 'owner'
    assert 'Secure' in headers['Set-Cookie']
    return headers['Set-Cookie'].split(';', 1)[0]


def main():
    cookie = owner_session()
    if len(sys.argv) > 1:
        restored, _ = request(f'/api/experiments/{sys.argv[1]}', cookie=cookie)
        assert restored['counts'] == {'succeeded': 2}
        return
    catalog, _ = request('/api/catalog', cookie=cookie)
    dataset = next(entry for entry in catalog['items'] if entry['data'].get('name') == 'EvalForge 50')
    rubric = next(entry for entry in catalog['items'] if entry['kind'] == 'rubric')
    run, _ = request('/api/experiments', cookie=cookie, body={
        'title': 'Hosted smoke test', 'dataset_id': dataset['id'], 'rubric_id': rubric['id'],
        'case_ids': ['case-011'], 'request_id': 'hosted-smoke',
        'limits': {'max_attempts': 2, 'max_output_tokens': 128, 'request_timeout_seconds': 10, 'max_elapsed_seconds': 300},
        'configurations': [
            {'id': 'precise', 'name': 'Precise', 'provider': 'fixture', 'model': 'precise'},
            {'id': 'flawed', 'name': 'Flawed', 'provider': 'fixture', 'model': 'flawed'},
        ],
    })
    for _ in range(30):
        current, _ = request(f"/api/experiments/{run['id']}", cookie=cookie)
        if current['counts'] == {'succeeded': 2}:
            print(run['id'])
            return
        time.sleep(1)
    raise RuntimeError('The hosted worker did not finish both fixture attempts.')


if __name__ == '__main__':
    main()
