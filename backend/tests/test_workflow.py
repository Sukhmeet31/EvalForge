import json
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from evalforge.main import create_app


OWNER_KEY = "test-owner-key-with-at-least-32-characters"
DIMENSIONS = ["correctness", "instruction_following", "clarity", "helpfulness", "tone"]


@pytest.fixture
def database_url(tmp_path):
    return f"sqlite:///{tmp_path / 'reviews.db'}"


def login(client, key):
    response = client.post('/api/session', json={'key': key})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def owner(database_url):
    with TestClient(create_app(database_url, OWNER_KEY)) as client:
        login(client, OWNER_KEY)
        yield client


@pytest.fixture
def reviewer(owner, database_url):
    key = owner.get('/api/workspace').json()['reviewer_key']
    with TestClient(create_app(database_url, OWNER_KEY)) as client:
        login(client, key)
        yield client


def assignment(client):
    items = client.get('/api/assignments').json()['items']
    return client.get(f"/api/assignments/{items[0]['id']}").json()


def form(item, outcome='tie', request_id='request-one'):
    quote = item['responses']['A'][:12]
    return {
        'outcome': outcome,
        'ratings': {side: {dimension: 3 for dimension in DIMENSIONS} for side in ['A', 'B']},
        'evidence': [{'side': 'A', 'kind': 'passage', 'quote': quote, 'start': 0, 'end': len(quote), 'note': 'This passage supports the stated judgment.'}],
        'rationale': 'Both responses adequately address the instruction.',
        'request_id': request_id,
    }


def submit(client, item, body=None):
    return client.post(f"/api/assignments/{item['id']}/submit", json=body or form(item))


def test_authentication_and_reviewer_scope(owner, reviewer, database_url):
    with TestClient(create_app(database_url, OWNER_KEY)) as anonymous:
        assert anonymous.get('/api/workspace').status_code == 401
        assert anonymous.get('/api/assignments').status_code == 401
        assert anonymous.post('/api/session', json={'key': 'wrong'}).status_code == 401
        assert anonymous.post('/api/session', json={'key': 'wrong-🧪'}).status_code == 401
    for endpoint in ['/api/workspace', '/api/report', '/api/export']:
        assert reviewer.get(endpoint).status_code == 403
    assert reviewer.post('/api/finalize', json={'abandon_pending': True}).status_code == 403


def test_assignments_are_blind_stable_and_have_ten_original_cases(reviewer):
    items = reviewer.get('/api/assignments').json()['items']
    assert len(items) == 10
    assert len({item['title'] for item in items}) == 10
    item = assignment(reviewer)
    assert reviewer.get(f"/api/assignments/{item['id']}").json() == item
    assert set(item['responses']) == {'A', 'B'}
    assert set(item['rubric']['dimensions']) == set(DIMENSIONS)
    encoded = json.dumps(item).lower()
    for forbidden in ['fixture-precise', 'fixture-flawed', 'model_id', 'provider', 'reviewer_key', 'owner_key', 'a_key', 'b_key']:
        assert forbidden not in encoded


@pytest.mark.parametrize('mutate', [
    lambda body: body.update(evidence=[]),
    lambda body: body['evidence'][0].update(quote='not an actual quote'),
    lambda body: body['evidence'][0].update(start=-1),
    lambda body: body.update(rationale='  '),
    lambda body: body['ratings']['A'].pop('tone'),
    lambda body: body['ratings']['A'].update(tone=6),
    lambda body: body['evidence'][0].update(note='  '),
])
def test_invalid_reviews_do_not_persist(reviewer, mutate):
    item = assignment(reviewer)
    body = form(item)
    mutate(body)
    assert submit(reviewer, item, body).status_code == 422
    assert reviewer.get(f"/api/assignments/{item['id']}").json()['status'] == 'pending'


def test_review_persists_after_restart_and_duplicate_is_idempotent(owner, reviewer, database_url):
    item = assignment(reviewer)
    body = form(item)
    first = submit(reviewer, item, body)
    assert first.status_code == 200, first.text
    assert submit(reviewer, item, body).json() == first.json()
    modified = deepcopy(body)
    modified['rationale'] = 'Changed content must not pass as the same request.'
    assert submit(reviewer, item, modified).status_code == 409
    modified['request_id'] = 'different-request'
    assert submit(reviewer, item, modified).status_code == 409
    with TestClient(create_app(database_url, OWNER_KEY)) as restarted:
        login(restarted, owner.get('/api/workspace').json()['reviewer_key'])
        saved = restarted.get(f"/api/assignments/{item['id']}").json()
        assert saved['status'] == 'submitted'
        assert saved['review']['rationale'] == body['rationale']
        assert saved['responses'] == item['responses']
    assert owner.get('/api/workspace').json()['submitted'] == 1


def test_partial_draft_survives_reload(reviewer):
    item = assignment(reviewer)
    draft = {'rationale': 'Still considering this case.', 'outcome': 'insufficient_evidence'}
    assert reviewer.put(f"/api/assignments/{item['id']}/draft", json={'data': draft}).status_code == 200
    assert reviewer.get(f"/api/assignments/{item['id']}").json()['draft'] == draft


def test_partial_ratings_draft_is_accepted_but_malformed_shapes_are_rejected(reviewer):
    item = assignment(reviewer)
    endpoint = f"/api/assignments/{item['id']}/draft"
    partial = {'ratings': {'A': {'correctness': 3}}}
    assert reviewer.put(endpoint, json={'data': partial}).status_code == 200
    assert reviewer.get(f"/api/assignments/{item['id']}").json()['draft'] == partial
    for malformed in [{'ratings': None}, {'ratings': {'A': 'invalid'}}, {'ratings': {'A': {'correctness': 99}}}, {'evidence': None}, {'rationale': 42}, {'unknown_field': 'unexpected'}]:
        assert reviewer.put(endpoint, json={'data': malformed}).status_code == 422
    assert reviewer.get(f"/api/assignments/{item['id']}").json()['draft'] == partial


def test_unicode_codepoint_evidence_and_omissions(reviewer):
    items = reviewer.get('/api/assignments').json()['items']
    unicode_item = next(item for item in items if item['category'] == 'Text handling')
    item = reviewer.get(f"/api/assignments/{unicode_item['id']}").json()
    side = next(side for side, text in item['responses'].items() if '🧪' in text)
    text = item['responses'][side]
    start = text.index('🧪')
    body = form(item)
    body['evidence'] = [{'side': side, 'kind': 'passage', 'start': start, 'end': start + 1, 'quote': '🧪', 'note': 'The requested symbol is preserved.'}]
    assert submit(reviewer, item, body).status_code == 200
    other = assignment(reviewer)
    omission = form(other, 'B', 'omission-request')
    omission['evidence'] = [{'side': 'A', 'kind': 'omission', 'note': 'The instruction asks for a concrete reason, which is absent.'}]
    assert submit(reviewer, other, omission).status_code == 200


def test_finalize_gates_identity_and_handles_missing_reviews(owner, reviewer):
    assert owner.get('/api/report').status_code == 409
    item = assignment(reviewer)
    assert submit(reviewer, item).status_code == 200
    assert owner.post('/api/finalize', json={'abandon_pending': False}).status_code == 409
    assert owner.post('/api/finalize', json={'abandon_pending': True}).status_code == 200
    report = owner.get('/api/report').json()
    assert report['submitted'] == 1
    assert report['abandoned'] == 9
    assert report['outcomes']['tie'] == 1
    assert report['decisive_reviews'] == 0
    assert all(row['win_share'] is None for row in report['configurations'])
    assert report['reviewer_agreement'] is None
    pending = next(item for item in reviewer.get('/api/assignments').json()['items'] if item['status'] == 'abandoned')
    detail = reviewer.get(f"/api/assignments/{pending['id']}").json()
    assert submit(reviewer, detail).status_code == 409
    exported = owner.get('/api/export').json()
    assert exported['provenance'] == 'authored_fixtures'
    assert len(exported['assignments']) == 10
    assert exported['assignments'][0]['review']['evidence'][0]['quote'] == item['responses']['A'][:12]
    assert OWNER_KEY not in json.dumps(exported)
    assert 'reviewer_key' not in json.dumps(exported)


def test_origin_and_host_validation(owner):
    assert owner.post('/api/finalize', headers={'Origin': 'https://unrelated.example'}, json={'abandon_pending': True}).status_code == 403
    assert owner.get('/api/workspace', headers={'Host': 'unrelated.example'}).status_code == 400


def test_empty_report_does_not_invent_scores(owner):
    assert owner.post('/api/finalize', json={'abandon_pending': True}).status_code == 200
    report = owner.get('/api/report').json()
    assert report['submitted'] == 0
    assert report['abandoned'] == 10
    assert report['decisive_reviews'] == 0
    assert report['latency_ms'] is None
    assert report['cost_usd'] is None
