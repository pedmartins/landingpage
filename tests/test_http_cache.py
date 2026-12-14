"""Cache das respostas do WordPress, compressão e Cache-Control."""
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site
import http_cache


def _post(title="Demo"):
    return [{
        "slug": "demo",
        "title": {"rendered": title},
        "date": "2026-01-01T00:00:00",
        "excerpt": {"rendered": ""},
        "content": {"rendered": "<p>Hi</p>"},
        "_embedded": {},
    }]


class _Response:
    def __init__(self, payload, status_code=200):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def test_wordpress_get_is_cached_and_reused_when_the_api_fails(monkeypatch):
    previous = site.WP_API_URL
    site.WP_API_URL = "https://wp.test"
    http_cache.clear()
    calls = {"n": 0}

    def fake_get(url, params=None, timeout=6):
        calls["n"] += 1
        if calls["n"] > 1:
            raise requests.ConnectionError("down")
        return _Response(_post())

    monkeypatch.setattr(http_cache.requests, "get", fake_get)
    try:
        first = site.get_wp_post_by_slug("demo")
        second = site.get_wp_post_by_slug("demo")
        assert calls["n"] == 1
        assert first["title"] == second["title"] == "Demo"

        for entry in http_cache._cache.values():
            entry["exp"] = 0
        stale = site.get_wp_post_by_slug("demo")
        assert stale["title"] == "Demo"
        assert calls["n"] == 2
    finally:
        site.WP_API_URL = previous
        http_cache.clear()


def test_parallel_misses_share_one_request(monkeypatch):
    http_cache.clear()
    calls = {"n": 0}
    started = []

    def fake_get(url, params=None, timeout=6):
        calls["n"] += 1
        started.append(url)
        return _Response({"ok": True})

    monkeypatch.setattr(http_cache.requests, "get", fake_get)
    import threading
    results = []

    def run():
        results.append(http_cache.cached_get("https://wp.test/one").json())

    threads = [threading.Thread(target=run) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert calls["n"] == 1
    assert results == [{"ok": True}] * 4
    http_cache.clear()


def test_html_cache_is_short_and_skips_forms(monkeypatch):
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "get_home_trainings", lambda *args, **kwargs: [])
    client = site.app.test_client()

    home = client.get("/")
    framework = client.get("/framework")
    book = client.get("/book")
    lab = client.get("/lab")
    for response in (home, framework):
        assert response.headers["Cache-Control"] == "public, max-age=300"
    for response in (book, lab):
        assert response.headers["Cache-Control"] == "private, no-store"
        assert "max-age=300" not in response.headers["Cache-Control"]

    redirect = client.get("/en/")
    assert redirect.status_code == 301
    assert "max-age=300" not in redirect.headers.get("Cache-Control", "")


def test_static_assets_get_a_long_cache_and_versioned_urls_are_immutable():
    client = site.app.test_client()
    favicon = client.get("/static/favicon.svg")
    assert favicon.headers["Cache-Control"] == "public, max-age=2592000"
    css = client.get("/static/fonts/fonts.css?v=abc")
    assert css.headers["Cache-Control"] == "public, max-age=31536000, immutable"
    font = client.get("/favicon.ico")
    assert font.status_code == 200
    assert font.headers["Cache-Control"] == "public, max-age=2592000"


def test_html_is_compressed_when_the_client_accepts_it(monkeypatch):
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "get_home_trainings", lambda *args, **kwargs: [])
    client = site.app.test_client()
    gzipped = client.get("/framework", headers={"Accept-Encoding": "gzip"})
    assert gzipped.headers["Content-Encoding"] == "gzip"
    assert gzipped.headers.get("Vary", "").lower().find("accept-encoding") != -1
    brotli = client.get("/framework", headers={"Accept-Encoding": "br, gzip"})
    assert brotli.headers["Content-Encoding"] == "br"
    plain = client.get("/framework")
    assert "Content-Encoding" not in plain.headers
    assert 'rel="canonical"' in plain.get_data(as_text=True)


def test_font_stylesheet_is_versioned():
    import hashlib
    import re
    css = open(os.path.join(site.app.static_folder, "fonts", "fonts.css"), encoding="utf-8").read()
    refs = re.findall(r"/static/fonts/([\w.-]+\.woff2)\?v=([0-9a-f]+)", css)
    assert len(refs) == 16
    for name, version in refs:
        digest = hashlib.sha256(
            open(os.path.join(site.app.static_folder, "fonts", name), "rb").read()
        ).hexdigest()[:12]
        assert version == digest, name

    client = site.app.test_client()
    html = client.get("/termos").get_data(as_text=True)
    assert "/static/fonts/fonts.css?v=" in html
    assert "asset_version" not in html


def test_gunicorn_preloads_workers_and_threads():
    procfile = open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "Procfile"), encoding="utf-8").read()
    assert "--workers 2" in procfile
    assert "--threads 4" in procfile
    assert "--preload" in procfile
    assert "app:app" in procfile
