"""O domínio canónico é https://www.ai-gov.network, sem ?lang."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site

ORIGIN = "https://www.ai-gov.network"


def test_apex_and_http_redirect_to_www_without_touching_healthchecks():
    client = site.app.test_client()
    apex = client.get("/framework", base_url="https://ai-gov.network")
    assert apex.status_code == 301
    assert apex.headers["Location"] == f"{ORIGIN}/framework"

    http = client.get(
        "/en",
        base_url="http://www.ai-gov.network",
        headers={"X-Forwarded-Proto": "http"},
    )
    assert http.status_code == 301
    assert http.headers["Location"] == f"{ORIGIN}/en"

    https = client.get(
        "/",
        base_url="https://www.ai-gov.network",
        headers={"X-Forwarded-Proto": "https"},
    )
    assert https.status_code == 200

    for base in ("http://localhost", "http://healthcheck.railway.app"):
        health = client.get("/", base_url=base)
        assert health.status_code == 200, base
        assert health.headers.get("Location") is None


def test_lang_query_redirects_to_the_clean_url():
    client = site.app.test_client()
    cases = {
        "/article/confirmation-bias-llm?lang=en": "/en/article/confirmation-bias-llm",
        "/article/confirmation-bias-llm?lang=pt": "/article/confirmation-bias-llm",
        "/article/confirmation-bias-llm-en?lang=en": "/en/article/confirmation-bias-llm",
        "/formacao/pecb-nis-2-directive-lead-implementer?lang=en":
            "/en/formacao/pecb-nis-2-directive-lead-implementer",
        "/formacao/pecb-nis-2-directive-lead-implementer?lang=pt":
            "/formacao/pecb-nis-2-directive-lead-implementer",
        "/?lang=en": "/en",
        "/en?lang=pt": "/",
        "/framework?lang=en": "/en/framework",
        "/en/observatory?lang=pt": "/observatorio",
        "/publicacoes/ai-gov?lang=en": "/en/publicacoes/ai-gov",
    }
    for path, target in cases.items():
        response = client.get(path)
        assert response.status_code == 301, path
        assert response.headers["Location"] == target, path

    combined = client.get(
        "/article/confirmation-bias-llm?lang=en",
        base_url="http://ai-gov.network",
        headers={"X-Forwarded-Proto": "http"},
    )
    assert combined.status_code == 301
    assert combined.headers["Location"] == f"{ORIGIN}/en/article/confirmation-bias-llm"

    kept = client.get("/article/foo?lang=en&utm_source=newsletter")
    assert kept.headers["Location"] == "/en/article/foo?utm_source=newsletter"


def test_clean_article_and_training_routes_and_hreflang(monkeypatch):
    monkeypatch.setattr(
        site, "get_wp_post_by_slug",
        lambda slug: {"title": "NIS 2", "slug": slug, "excerpt": "", "date": "2026-12-07",
                      "content": "", "tags": [], "image_url": "", "card_img": "", "author": {}},
    )
    monkeypatch.setattr(site, "training_catalog_configured", lambda: True)
    monkeypatch.setattr(
        site, "get_training_course",
        lambda slug: {
            "slug": slug, "name": "NIS 2", "short_description": "", "description": "",
            "categories": ["PECB"], "editions": [], "en": {"name": "NIS 2"},
        },
    )
    client = site.app.test_client()

    en = client.get("/en/article/nis2-dezembro-2026")
    assert en.status_code == 200
    html = en.get_data(as_text=True)
    assert 'rel="canonical" href="https://www.ai-gov.network/en/article/nis2-dezembro-2026"' in html
    assert 'hreflang="pt-PT" href="https://www.ai-gov.network/article/nis2-dezembro-2026"' in html
    assert 'hreflang="en" href="https://www.ai-gov.network/en/article/nis2-dezembro-2026"' in html
    assert 'hreflang="x-default" href="https://www.ai-gov.network/article/nis2-dezembro-2026"' in html
    assert "?lang=" not in html
    assert 'href="/article/nis2-dezembro-2026"' in html
    assert 'href="/en/article/nis2-dezembro-2026"' in html

    training = client.get("/en/formacao/pecb-nis-2")
    body = training.get_data(as_text=True)
    assert training.status_code == 200
    assert 'rel="canonical" href="https://www.ai-gov.network/en/formacao/pecb-nis-2"' in body
    assert 'hreflang="en" href="https://www.ai-gov.network/en/formacao/pecb-nis-2"' in body
    assert "?lang=" not in body


def test_home_hreflang_sitemap_and_robots(monkeypatch):
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "get_home_trainings", lambda *args, **kwargs: [])
    client = site.app.test_client()
    home = client.get("/").get_data(as_text=True)
    en = client.get("/en").get_data(as_text=True)
    for html, canonical in (
        (home, "https://www.ai-gov.network/"),
        (en, "https://www.ai-gov.network/en"),
    ):
        assert f'rel="canonical" href="{canonical}"' in html
        assert 'hreflang="pt-PT" href="https://www.ai-gov.network/"' in html
        assert 'hreflang="en" href="https://www.ai-gov.network/en"' in html
        assert 'hreflang="x-default" href="https://www.ai-gov.network/"' in html
        assert "https://ai-gov.network/" not in html.replace("https://www.ai-gov.network/", "")

    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert f"Sitemap: {ORIGIN}/sitemap.xml" in robots.get_data(as_text=True)

    sitemap = client.get("/sitemap.xml").get_data(as_text=True)
    assert "https://www.ai-gov.network/" in sitemap
    assert "https://ai-gov.network/" not in sitemap.replace("https://www.ai-gov.network/", "")
    assert "?lang" not in sitemap
    assert "<lastmod>2026-12-07</lastmod>" in sitemap
    assert 'hreflang="en"' in sitemap
    assert 'hreflang="x-default"' in sitemap
    assert f"{ORIGIN}/en</loc>" in sitemap
    assert "/webhooks/meta" not in sitemap
