"""Barra final a mais: 301 para o caminho sem barra, num único salto."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site

ORIGIN = "https://www.ai-gov.network"


def _client(monkeypatch):
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "get_home_trainings", lambda *args, **kwargs: [])
    return site.app.test_client()


def test_slash_redirects_once_to_the_path_that_already_responds(monkeypatch):
    client = _client(monkeypatch)
    cases = {
        "/en/": "/en",
        "/framework/": "/framework",
        "/en/?utm_source=newsletter&utm_medium=email":
            "/en?utm_source=newsletter&utm_medium=email",
        "/framework/?lang=en": "/en/framework",
        "/en/?lang=pt": "/",
        "/article/demo/?utm_source=newsletter":
            "/article/demo?utm_source=newsletter",
        "/no-such-page/": "/no-such-page",
        "/static/no-such-file.css/": "/static/no-such-file.css",
    }
    for path, target in cases.items():
        response = client.get(path)
        assert response.status_code == 301, path
        assert response.headers["Location"] == target, path
        path_only = response.headers["Location"].split("?")[0]
        assert path_only == "/" or not path_only.endswith("/"), path
        follow = client.get(target)
        assert follow.status_code != 301, path


def test_root_and_routes_that_already_answer_with_a_slash_stay(monkeypatch):
    client = _client(monkeypatch)
    for path in ("/", "/pt", "/pt/", "/pt/?utm_source=linkedin&utm_medium=social",
                 "/static/favicon.svg/", "/en", "/framework"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers.get("Location") is None, path


def test_apex_slash_www_and_query_collapse_into_one_redirect(monkeypatch):
    client = _client(monkeypatch)
    response = client.get(
        "/en/?utm_source=newsletter",
        base_url="http://ai-gov.network",
        headers={"X-Forwarded-Proto": "http"},
    )
    assert response.status_code == 301
    assert response.headers["Location"] == f"{ORIGIN}/en?utm_source=newsletter"

    www = client.get(
        "/en/",
        base_url="https://www.ai-gov.network",
        headers={"X-Forwarded-Proto": "https"},
    )
    assert www.status_code == 301
    assert www.headers["Location"] == f"{ORIGIN}/en"

    bare = client.get(
        "/en",
        base_url="https://www.ai-gov.network",
        headers={"X-Forwarded-Proto": "https"},
    )
    assert bare.status_code == 200


def test_webhook_slash_stays_on_the_same_host():
    client = site.app.test_client()
    response = client.get(
        "/webhooks/meta/?hub=1",
        base_url="https://ai-gov.network",
    )
    assert response.status_code == 301
    assert response.headers["Location"] == "/webhooks/meta?hub=1"
