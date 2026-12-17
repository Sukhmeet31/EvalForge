from collections import Counter
from fastapi.testclient import TestClient

from evalforge.catalog import listing, seed_catalog
from evalforge.database import open_database
from evalforge.providers import execute
from evalforge.main import create_app
from test_workflow import OWNER_KEY, assignment, database_url, form, owner, reviewer, submit


def test_release_dataset_has_fifty_balanced_runnable_cases(tmp_path):
    engine = open_database(f'sqlite:///{tmp_path / "dataset.db"}')
    seed_catalog(engine)
    datasets = [entry['data'] for entry in listing(engine)['items'] if entry['kind'] == 'dataset']
    release = next(dataset for dataset in datasets if dataset['version'] == '1.1')
    assert sorted(Counter(case['category'] for case in release['cases']).values()) == [10] * 5
    for case in release['cases']:
        outputs = [execute({'provider': 'fixture', 'model': model}, case, 5) for model in ('precise', 'flawed')]
        assert all(result.status == 'succeeded' for result in outputs)
        assert outputs[0].output != outputs[1].output


def test_revisions_preserve_prior_review_and_reject_stale_writes(owner, reviewer):
    item = assignment(reviewer)
    assert submit(reviewer, item).status_code == 200
    path = f"/api/assignments/{item['id']}/revisions"
    change = {'expected_revision': 1, 'reason': 'Corrected the preference.', 'review': form(item, 'A', 'revision-two')}
    result = reviewer.post(path, json=change)
    assert result.status_code == 200
    assert reviewer.post(path, json=change).json() == result.json()
    assert reviewer.post(path, json={**change, 'review': form(item, 'B', 'revision-three')}).status_code == 409
    current = reviewer.get(f"/api/assignments/{item['id']}").json()
    assert current['review']['outcome'] == 'A'
    assert current['revision_history'][0]['review']['outcome'] == 'tie'
    assert owner.post('/api/finalize', json={'abandon_pending': True}).status_code == 200
    assert reviewer.post(path, json={'expected_revision': 2, 'reason': 'Reconsidered.', 'review': form(item, 'B', 'revision-three')}).status_code == 200
    assert reviewer.get(f"/api/assignments/{item['id']}").json()['unblinded'] is True
    assert owner.get('/api/report').json()['outcomes']['A'] == 1


def test_grader_counts_only_overlapping_valid_judgments():
    from evalforge.grading import compare

    cases = [
        {'id': 'a', 'title': 'Exact', 'case_data': {'reference': 'Exact output: 7\nCommon trap: Count too low.'}, 'outputs': {'A': '7', 'B': '6'}, 'human': 'B'},
        {'id': 'b', 'title': 'Exact', 'case_data': {'reference': 'Exact output: 7'}, 'outputs': {'A': '7', 'B': '7'}, 'human': None},
        {'id': 'c', 'title': 'Open', 'case_data': {'reference': 'Ask for more evidence.'}, 'outputs': {'A': 'Ask', 'B': 'Guess'}, 'human': 'A'},
    ]
    result = compare(cases)
    assert (result['graded'], result['overlap'], result['agreements'], result['disagreements']) == (2, 1, 0, 1)
    assert result['items'][0]['automated'] == 'A'
    assert result['items'][2]['automated'] is None


def test_hosted_workbench_uses_pinned_origin_and_secure_sessions(tmp_path):
    origin = 'https://evalforge.example.test'
    app = create_app(f'sqlite:///{tmp_path / "hosted.db"}', OWNER_KEY, public_origin=origin)
    with TestClient(app, base_url=origin) as client:
        assert client.get('/api/catalog').status_code == 401
        assert client.get('/api/health', headers={'host': 'unexpected.example.test'}).status_code == 400
        assert client.post('/api/session', json={'key': OWNER_KEY}, headers={'origin': 'https://unexpected.example.test'}).status_code == 403
        assert client.post('/api/session', content=iter([b' ' * 32768, b' ' * 32769]),
                           headers={'origin': origin, 'content-type': 'application/json'}).status_code == 413
        response = client.post('/api/session', json={'key': OWNER_KEY}, headers={'origin': origin})
        assert response.status_code == 200 and 'Secure' in response.headers['set-cookie']
        assert client.get('/api/catalog').status_code == 200

