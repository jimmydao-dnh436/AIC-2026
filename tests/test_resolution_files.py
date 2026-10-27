import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.handler import resolution_files as files


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(files, 'OUTPUT_DIR', tmp_path / 'output')
    app = FastAPI()
    app.include_router(files.router)
    return TestClient(app)


def payload(**extra):
    return dict(query_text='Vườn trầu Cần Thơ', task_type='kis', resolution={
        'visual_context': 'Vườn trầu', 'historical_entities': [
            {'designation': 'Hậu Giang', 'confidence': 0.95}],
        'api_key': 'must-not-be-saved',
    }, **extra)


def test_save_list_load_and_deduplicate(client):
    first = client.post('/search/resolutions', json=payload())
    assert first.status_code == 200
    name = first.json()['filename']
    assert client.post('/search/resolutions', json=payload()).json()['filename'] == name
    listing = client.get('/search/resolutions').json()['files']
    assert len(listing) == 1
    loaded = client.get('/search/resolutions/' + name).json()
    assert loaded['query_text'] == 'Vườn trầu Cần Thơ'
    assert loaded['resolution']['historical_entities'][0]['designation'] == 'Hậu Giang'
    assert 'must-not-be-saved' not in (files.OUTPUT_DIR / name).read_text(encoding='utf-8')


def test_named_file_no_overwrite(client):
    assert client.post('/api/search/resolutions', json=payload(filename='Cần Thơ')).status_code == 200
    changed = payload(filename='Cần Thơ.json')
    changed['resolution']['visual_context'] = 'Khác'
    assert client.post('/search/resolutions', json=changed).status_code == 409
    assert client.get('/api/search/resolutions/Cần Thơ.json').json()['resolution']['visual_context'] == 'Vườn trầu'


@pytest.mark.parametrize('name', ['../escape', 'D:\\escape', 'foo/bar', 'CON', 'nul.json', 'a:b', '..', 'a' * 101])
def test_reject_unsafe_names(client, name):
    assert client.post('/search/resolutions', json=payload(filename=name)).status_code == 422


def test_invalid_plan_and_missing_file(client):
    body = payload()
    body['resolution']['historical_entities'][0]['confidence'] = 0.1
    assert client.post('/search/resolutions', json=body).status_code == 422
    assert client.get('/search/resolutions/missing.json').status_code == 404
    assert client.get('/search/resolutions').json() == {'files': []}


def test_skip_unrelated_or_corrupt_files(client):
    files.OUTPUT_DIR.mkdir()
    (files.OUTPUT_DIR / 'bad.json').write_text('{broken')
    (files.OUTPUT_DIR / 'report.json').write_text('{"results": []}')
    assert client.get('/search/resolutions').json() == {'files': []}
