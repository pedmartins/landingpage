"""Painel de consultores ao pairar em Agendar / Book."""
import os
import sys

import requests
from flask import render_template

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PAGES = [
    ("/", "Agendar", "/book", "Ver perfil"),
    ("/en", "Book", "/en/book", "View profile"),
    ("/framework", "Agendar", "/book", "Ver perfil"),
    ("/en/framework", "Book", "/en/book", "View profile"),
    ("/observatorio", "Agendar", "/book", "Ver perfil"),
    ("/en/observatory", "Book", "/en/book", "View profile"),
    ("/publicacoes", "Agendar", "/book", "Ver perfil"),
    ("/en/publicacoes", "Book", "/en/book", "View profile"),
    ("/book", "Agendar", "/book", "Ver perfil"),
    ("/en/book", "Book", "/en/book", "View profile"),
    ("/politica-de-privacidade", "Agendar", "/book", "Ver perfil"),
    ("/en/privacy-policy", "Book", "/en/book", "View profile"),
    ("/termos", "Agendar", "/book", "Ver perfil"),
    ("/en/terms", "Book", "/en/book", "View profile"),
    ("/lab", "Book", "/en/book", "View profile"),
    ("/framework/agentes", "Agendar", "/book", "Ver perfil"),
    ("/en/framework/agents", "Book", "/en/book", "View profile"),
]


class _Response:
    def __init__(self, payload, status_code=200):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def _ana():
    return {
        "id": 9,
        "slug": "ana-costa",
        "name": "Ana Costa",
        "headline_pt": "Senior Adviser, Risco",
        "headline_en": "Senior Adviser, Risk",
        "bio_pt": "Bio.",
        "bio_en": "Bio.",
        "photo": {"full": "https://cdn.example/ana.jpg", "medium": "https://cdn.example/ana-m.jpg"},
        "linkedin": "https://www.linkedin.com/in/ana",
        "booking_url": "https://book.example/ana",
        "featured": True,
        "order": 2,
    }


def _zoe():
    return {
        "id": 4,
        "slug": "zoe-nunes",
        "name": "Zoe Nunes",
        "headline_pt": "Senior Adviser, Política",
        "headline_en": "Senior Adviser, Policy",
        "bio_pt": "Bio.",
        "bio_en": "Bio.",
        "photo": {"full": "https://cdn.example/zoe.jpg", "medium": "https://cdn.example/zoe-m.jpg"},
        "linkedin": "https://www.linkedin.com/in/zoe",
        "booking_url": "https://book.example/zoe",
        "featured": False,
        "order": 0,
    }


def _pedro():
    return {
        "id": 1,
        "slug": "pedro-martins",
        "name": "Pedro Martins",
        "headline_pt": site.PEDRO_HEADLINE,
        "headline_en": site.PEDRO_HEADLINE,
        "bio_pt": site.PEDRO_BIO_PT,
        "bio_en": site.PEDRO_BIO_EN,
        "linkedin": site.PEDRO_LINKEDIN,
        "booking_url": "https://book.example/pedro",
        "featured": False,
        "order": 1,
    }


def _use(monkeypatch, payload):
    site.clear_senior_advisers_cache()
    previous = site.WP_API_URL
    site.WP_API_URL = "https://wp.test"
    monkeypatch.setattr(site, "cached_get", lambda *args, **kwargs: _Response(payload))
    return previous


def _restore(previous):
    site.WP_API_URL = previous
    site.clear_senior_advisers_cache()


def _strip(html):
    return html.split('id="adviser-strip"', 1)[1].split("</div>\n<script", 1)[0]


def test_every_header_has_the_strip_and_the_booking_trigger():
    client = site.app.test_client()
    for path, label, href, profile_label in PAGES:
        page = client.get(path)
        assert page.status_code == 200, path
        html = page.get_data(as_text=True)
        assert html.count('id="adviser-strip"') == 1, path
        assert 'aria-controls="adviser-strip"' in html, path
        assert 'data-adviser-strip' in html, path
        assert f'aria-expanded="false"' in html, path
        nav = html.split('id="site-nav-links"', 1)[1].split("</ul>", 1)[0]
        assert nav.count("data-adviser-strip") == 1, path
        assert f'href="{href}"' in nav, path
        assert f">{label}</a>" in nav, path
        assert profile_label in html, path
        assert 'class="header-cta"' in html, path
        assert "adviser-strip.css?v=" in html, path
        assert "adviser-strip.js?v=" in html, path
        assert 'data-adviser-strip="toggle"' in html, path
        assert 'aria-controls="adviser-strip"' in html, path
        assert 'id="nav-adviser-card"' not in html, path
        assert "adviser-card.js" not in html, path
        # O painel fica no fluxo, por cima da margem que antes era da missão.
        assert 'class="page-mission"' in html, path
        assert 'id="adviser-strip"' in html.split('class="page-mission"', 1)[0]


def test_cards_follow_order_language_and_featured_flag(monkeypatch):
    previous = _use(monkeypatch, [_ana(), _pedro(), _zoe()])
    try:
        client = site.app.test_client()
        pt = client.get("/").get_data(as_text=True)
        en = client.get("/en").get_data(as_text=True)
        pt_strip = _strip(pt)
        en_strip = _strip(en)
        assert pt_strip.index('data-slug="zoe-nunes"') < pt_strip.index('data-slug="pedro-martins"')
        assert pt_strip.index('data-slug="pedro-martins"') < pt_strip.index('data-slug="ana-costa"')
        assert 'class="adv-card is-featured"' in pt_strip
        assert pt_strip.count('class="adv-card is-featured"') == 1
        assert "Senior Adviser, Risco" in pt_strip
        assert "Senior Adviser, Risk" not in pt_strip
        assert "Senior Adviser, Risk" in en_strip
        assert "Senior Adviser, Política" not in en_strip
        assert 'href="/consultores/ana-costa"' in pt_strip
        assert 'href="/book?consultor=ana-costa"' in pt_strip
        assert 'href="/en/advisers/zoe-nunes"' in en_strip
        assert 'href="/en/book?consultor=zoe-nunes"' in en_strip
        assert "Ver perfil" in pt_strip and ">Agendar</a>" in pt_strip
        assert "View profile" in en_strip and ">Book</a>" in en_strip
        assert 'src="https://cdn.example/ana-m.jpg"' in pt_strip
        assert 'href="https://www.linkedin.com/in/ana"' in pt_strip
        assert 'aria-label="LinkedIn, Ana Costa"' in pt_strip
        assert "hidden" in pt_strip  # setas só quando o JS mede overflow
        assert 'id="nav-adviser-card"' not in pt
        assert 'data-adviser-strip="toggle"' in pt
    finally:
        _restore(previous)


def test_profile_url_replaces_the_landing_link(monkeypatch):
    ana = _ana()
    ana["profile_url"] = "https://platform.ai-gov.network/consultor/ana-costa/"
    ana["vcard_url"] = "https://platform.ai-gov.network/wp-json/aigov/v1/senior-advisers/ana-costa/vcard"
    zoe = _zoe()
    previous = _use(monkeypatch, [ana, zoe])
    try:
        client = site.app.test_client()
        pt = client.get("/").get_data(as_text=True)
        en = client.get("/en").get_data(as_text=True)
        pt_strip = _strip(pt)
        en_strip = _strip(en)
        assert 'href="https://platform.ai-gov.network/consultor/ana-costa/"' in pt_strip
        assert 'href="https://platform.ai-gov.network/consultor/ana-costa/?lang=en"' in en_strip
        assert 'href="/consultores/zoe-nunes"' in pt_strip
        assert 'href="/en/advisers/zoe-nunes"' in en_strip
        advisers = {item["slug"]: item for item in site.get_senior_advisers()}
        assert advisers["ana-costa"]["profile_url"].endswith("/consultor/ana-costa/")
        assert advisers["ana-costa"]["vcard_url"].endswith("/ana-costa/vcard")
        assert advisers["zoe-nunes"]["profile_url"] == ""
    finally:
        _restore(previous)


def test_endpoint_failure_still_renders_the_fallback(monkeypatch):
    site.clear_senior_advisers_cache()
    previous = site.WP_API_URL
    site.WP_API_URL = "https://wp.test"

    def boom(*args, **kwargs):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(site, "cached_get", boom)
    try:
        page = site.app.test_client().get("/")
        assert page.status_code == 200
        html = page.get_data(as_text=True)
        assert 'data-slug="pedro-martins"' in html
        assert "Ver perfil" in html
        assert 'href="/book?consultor=pedro-martins"' in html
        assert "PM" in html
        profile = site.app.test_client().get("/consultores/pedro-martins")
        assert profile.status_code == 200
        listing = site.app.test_client().get("/consultores")
        assert listing.status_code == 301
        assert listing.headers["Location"] == "/?consultores=1"
        assert site.adviser_qr_target("pedro-martins", "pt").startswith(
            "https://www.ai-gov.network/consultores/pedro-martins?"
        )
        en = site.app.test_client().get("/en/book")
        assert en.status_code == 200
        assert 'data-slug="pedro-martins"' in en.get_data(as_text=True)
        assert "<a href=\"/book\">PT</a>" in en.get_data(as_text=True)
    finally:
        _restore(previous)


def test_context_processor_survives_an_unexpected_error(monkeypatch):
    def broken():
        raise RuntimeError("nope")

    monkeypatch.setattr(site, "get_senior_advisers", broken)
    with site.app.test_request_context("/"):
        values = site.inject_author()
    assert values["featured_adviser"]["slug"] == "pedro-martins"
    assert values["senior_advisers"][0]["slug"] == "pedro-martins"


def test_article_and_training_templates_include_the_strip():
    course = {
        "slug": "iso-42001",
        "name": "ISO 42001",
        "short_description": "",
        "description": "",
        "image": None,
        "category": "",
        "standard": "",
        "level": "",
        "duration": "",
        "languages": [],
        "sessions": [],
        "enquiry_url": "",
    }
    article = {
        "slug": "demo",
        "title": "Demo",
        "date": "2026-01-01",
        "excerpt": "",
        "content": "",
        "tags": [],
        "image_url": "",
        "author": {},
    }
    with site.app.app_context():
        pt_course = render_template("formacao.html", course=course, lang="pt")
        en_course = render_template("formacao.html", course=course, lang="en")
        pt_article = render_template("article.html", article=article, lang="pt")
        en_article = render_template("article.html", article=article, lang="en")
    assert 'id="adviser-strip"' in pt_course and ">Agendar</a>" in pt_course
    assert 'href="/en/book"' in en_course and ">Book</a>" in en_course
    assert "Ver perfil" in pt_article and "View profile" in en_article


def test_strip_styles_and_script_match_the_framework_carousel():
    css = open(os.path.join(ROOT, "static", "adviser-strip.css"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "static", "adviser-strip.js"), encoding="utf-8").read()
    mission = open(os.path.join(ROOT, "templates", "_mission_strip.html"), encoding="utf-8").read()
    assert "transition: height 0.35s ease" in css
    assert "transition: transform 0.6s cubic-bezier(.22, 1, .36, 1)" in css
    assert ".adv-nav" in css and ".adv-dot" in css
    assert "prefers-reduced-motion" in css
    assert "translateX(" in js
    assert "Escape" in js
    assert "aria-expanded" in js
    assert "CLOSE_DELAY" in js
    assert "preventDefault" in js
    assert '=== "toggle"' in js
    assert 'params.get("consultores")' in js
    assert 'hash === "consultores"' in js
    assert "margin: 0;" in mission or "margin: 0" in mission
    assert "margin-top: 5.1rem" not in mission
