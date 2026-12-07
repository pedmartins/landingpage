"""O caminho /pt mostra a página inicial em português, como /en mostra a inglesa."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app


def test_pt_path_serves_the_portuguese_home_with_canonical_root(monkeypatch):
    monkeypatch.setattr("app.get_wp_posts", lambda **kwargs: [])
    client = app.test_client()
    for path in ("/pt", "/pt/", "/pt?utm_source=linkedin&utm_medium=social"):
        resp = client.get(path)
        assert resp.status_code == 200, path
        html = resp.get_data(as_text=True)
        assert 'lang="pt' in html
        assert '<link rel="canonical" href="https://www.ai-gov.network/">' in html


def test_root_and_en_still_work(monkeypatch):
    monkeypatch.setattr("app.get_wp_posts", lambda **kwargs: [])
    client = app.test_client()
    assert client.get("/").status_code == 200
    assert client.get("/en").status_code == 200
