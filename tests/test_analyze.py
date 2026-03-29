import pytest
from fastapi.testclient import TestClient
from services.requirement_analyzer.main import app


@pytest.fixture(autouse=True)
def set_env(monkeypatch):
    monkeypatch.setenv('LLM_MODEL', 'gpt-4o-mini')
    monkeypatch.setenv('EMBEDDINGS_MODEL', 'text-embedding-3-large')


def test_analyze_rejects_empty():
    client = TestClient(app)
    r = client.post('/analyze', json={'requirement': ''})
    assert r.status_code == 400


def test_analyze_non_issue_heuristic():
    client = TestClient(app)
    r = client.post('/analyze', json={'requirement': 'This is a feature request for new dashboard charts.'})
    assert r.status_code == 200
    body = r.json()
    assert body['classification'] == 'not_issue'


def test_analyze_issue_flow_without_llm(monkeypatch):
    # Simulate missing OPENAI_API_KEY to exercise degraded pipeline
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    client = TestClient(app)
    r = client.post('/analyze', json={'requirement': 'API returns 500 when uploading image larger than 5MB'})
    assert r.status_code == 200
    body = r.json()
    assert body['classification'] == 'issue'
    assert 'generated_description' in body
    assert body['degraded'] is True
