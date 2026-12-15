"""Perfis de senior advisers: fallback, páginas, sitemap, QR e marcação."""
import io
import os
import sys

import requests
import segno
from markupsafe import escape

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import http_cache
import app as site

ORIGIN = "https://www.ai-gov.network"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
        "bio_pt": "Bio em português, com detalhe suficiente.",
        "bio_en": "English bio, with enough detail.",
        "photo": {
            "full": "https://cdn.example/ana.jpg",
            "medium": "https://cdn.example/ana-m.jpg",
        },
        "linkedin": "https://www.linkedin.com/in/ana",
        "booking_url": "https://book.example/ana",
        "featured": True,
        "order": 1,
        "email": "ana@example.com",
        "user_login": "ana",
        "roles": ["senior_adviser"],
    }


def _pedro_row():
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
        "order": 2,
    }


def _use_payload(monkeypatch, payload):
    site.clear_senior_advisers_cache()
    previous = site.WP_API_URL
    site.WP_API_URL = "https://wp.test"
    monkeypatch.setattr(site, "cached_get", lambda *args, **kwargs: _Response(payload))
    return previous


def _restore(previous):
    site.WP_API_URL = previous
    site.clear_senior_advisers_cache()
    http_cache.clear()


def test_fallback_when_the_endpoint_fails(monkeypatch):
    site.clear_senior_advisers_cache()
    previous = site.WP_API_URL
    site.WP_API_URL = "https://wp.test"
    calls = {"n": 0}

    def boom(*args, **kwargs):
        calls["n"] += 1
        raise requests.ConnectionError("down")

    monkeypatch.setattr(site, "cached_get", boom)
    try:
        advisers = site.get_senior_advisers()
        again = site.get_senior_advisers()
        assert calls["n"] == 1
        assert again[0]["slug"] == advisers[0]["slug"] == "pedro-martins"
        assert advisers[0]["initials"] == "PM"
        assert advisers[0]["photo_full"] == ""
        assert advisers[0]["photo_medium"] == ""
        assert advisers[0]["linkedin"] == site.PEDRO_LINKEDIN
        assert advisers[0]["headline_pt"] == site.PEDRO_HEADLINE
        assert advisers[0]["headline_en"] == site.PEDRO_HEADLINE
        assert advisers[0]["booking_url"] == site.DEFAULT_ZOHO_BOOKINGS_URL
        assert advisers[0]["featured"] is True
        assert "email" not in advisers[0]
    finally:
        _restore(previous)


def test_fallback_when_the_endpoint_returns_nothing(monkeypatch):
    previous = _use_payload(monkeypatch, [])
    try:
        assert site.get_senior_advisers()[0]["slug"] == "pedro-martins"
        site.clear_senior_advisers_cache()
        monkeypatch.setattr(site, "cached_get", lambda *args, **kwargs: _Response({"advisers": []}))
        assert site.get_senior_advisers()[0]["slug"] == "pedro-martins"
        site.clear_senior_advisers_cache()
        monkeypatch.setattr(
            site, "cached_get", lambda *args, **kwargs: _Response({"code": "rest_no_route"}, 404)
        )
        assert site.get_senior_advisers()[0]["slug"] == "pedro-martins"
    finally:
        _restore(previous)


def test_payload_is_sorted_and_drops_private_fields(monkeypatch):
    previous = _use_payload(monkeypatch, [_pedro_row(), _ana()])
    try:
        advisers = site.get_senior_advisers()
        assert [item["slug"] for item in advisers] == ["ana-costa", "pedro-martins"]
        assert "email" not in advisers[0]
        assert "user_login" not in advisers[0]
        assert "roles" not in advisers[0]
        assert advisers[0]["photo_medium"] == "https://cdn.example/ana-m.jpg"
    finally:
        _restore(previous)


def test_featured_selection_prefers_the_flag_then_pedro_then_the_first():
    ana = {"slug": "ana-costa", "name": "Ana Costa", "featured": False}
    pedro = {"slug": "pedro-martins", "name": "Pedro Martins", "featured": False}
    zoe = {"slug": "zoe-nunes", "name": "Zoe Nunes", "featured": False}
    assert site.select_featured([ana, pedro])["slug"] == "pedro-martins"
    ana["featured"] = True
    assert site.select_featured([pedro, ana])["slug"] == "ana-costa"
    pedro["featured"] = True
    assert site.select_featured([ana, pedro])["slug"] == "ana-costa"
    assert site.select_featured([zoe])["slug"] == "zoe-nunes"
    assert site.select_featured([])["slug"] == "pedro-martins"


def test_wp_author_uses_cached_get(monkeypatch):
    previous = site.WP_API_URL
    site.WP_API_URL = "https://wp.test"
    http_cache.clear()
    calls = {"n": 0}

    def fake_get(url, params=None, timeout=6):
        calls["n"] += 1
        return _Response({
            "name": "Pedro Martins",
            "url": site.PEDRO_LINKEDIN,
            "description": "Senior Adviser, AI Governance & Strategy",
        })

    monkeypatch.setattr(http_cache.requests, "get", fake_get)
    try:
        first = site.get_wp_author(1)
        second = site.get_wp_author(1)
        assert calls["n"] == 1
        assert first["name"] == "Pedro Martins"
        assert first["initials"] == "PM"
        assert second["description"].startswith("Senior Adviser")
    finally:
        site.WP_API_URL = previous
        http_cache.clear()


def test_profile_pages_titles_jsonld_and_missing_slug():
    client = site.app.test_client()
    pt = client.get("/consultores/pedro-martins")
    en = client.get("/en/advisers/pedro-martins")
    assert pt.status_code == 200
    assert en.status_code == 200
    assert pt.headers["Cache-Control"] == "public, max-age=300"
    assert en.headers["Cache-Control"] == "public, max-age=300"
    assert pt.mimetype == "text/html"

    pt_html = pt.get_data(as_text=True)
    en_html = en.get_data(as_text=True)
    title = "Pedro Martins, Senior Adviser, AI Governance &amp; Strategy | AI Governance Network"
    assert f"<title>{title}</title>" in pt_html
    assert f"<title>{title}</title>" in en_html
    pt_desc = site._meta_description(site.PEDRO_HEADLINE, site.PEDRO_BIO_PT)
    en_desc = site._meta_description(site.PEDRO_HEADLINE, site.PEDRO_BIO_EN)
    assert f'name="description" content="{escape(pt_desc)}"' in pt_html
    assert f'name="description" content="{escape(en_desc)}"' in en_html
    assert 'rel="canonical" href="https://www.ai-gov.network/consultores/pedro-martins"' in pt_html
    assert 'rel="canonical" href="https://www.ai-gov.network/en/advisers/pedro-martins"' in en_html
    assert 'hreflang="pt-PT" href="https://www.ai-gov.network/consultores/pedro-martins"' in pt_html
    assert 'hreflang="en" href="https://www.ai-gov.network/en/advisers/pedro-martins"' in pt_html
    assert 'hreflang="x-default" href="https://www.ai-gov.network/consultores/pedro-martins"' in en_html
    assert '"@type": "ProfilePage"' in pt_html
    assert '"@type": "Person"' in pt_html
    assert '"jobTitle": "Senior Adviser, AI Governance & Strategy"' in pt_html
    assert f'"sameAs": ["{site.PEDRO_LINKEDIN}"]' in pt_html
    assert '"worksFor"' in pt_html
    assert '"name": "AI Governance Network"' in pt_html
    assert "PM" in pt_html
    for html in (pt_html, en_html):
        assert "adviser-qr" not in html
        assert "qr.png" not in html
        assert "qr.svg" not in html
        assert "Descarregar QR" not in html
        assert "Download QR" not in html
    assert "Artigos publicados" not in pt_html
    assert "Published articles" not in en_html
    assert "Agendar sessão" in pt_html
    assert "Book a session" in en_html
    assert 'href="/book?consultor=pedro-martins"' in pt_html
    assert 'href="/en/book?consultor=pedro-martins"' in en_html

    index = client.get("/consultores")
    index_en = client.get("/en/advisers")
    assert index.status_code == 301
    assert index_en.status_code == 301
    assert index.headers["Location"] == "/?consultores=1"
    assert index_en.headers["Location"] == "/en?consultores=1"
    home = client.get("/?consultores=1")
    home_en = client.get("/en?consultores=1")
    assert home.status_code == 200
    assert home_en.status_code == 200
    assert 'id="adviser-strip"' in home.get_data(as_text=True)
    assert 'id="adviser-strip"' in home_en.get_data(as_text=True)

    assert client.get("/consultores/nao-existe").status_code == 404
    assert client.get("/en/advisers/nao-existe").status_code == 404
    assert client.get("/consultores/nao-existe/qr.png").status_code == 404


def test_profile_with_photo_sets_og_image_and_jsonld(monkeypatch):
    previous = _use_payload(monkeypatch, [_ana(), _pedro_row()])
    try:
        html = site.app.test_client().get("/consultores/ana-costa").get_data(as_text=True)
        assert 'property="og:image" content="https://cdn.example/ana.jpg"' in html
        assert '"image": "https://cdn.example/ana.jpg"' in html
        assert '"sameAs": ["https://www.linkedin.com/in/ana"]' in html
        assert "Ana Costa, Senior Adviser, Risco | AI Governance Network" in html
        en = site.app.test_client().get("/en/advisers/ana-costa").get_data(as_text=True)
        assert "Ana Costa, Senior Adviser, Risk | AI Governance Network" in en
    finally:
        _restore(previous)


def test_header_name_toggles_the_strip_and_does_not_navigate():
    client = site.app.test_client()
    home = client.get("/").get_data(as_text=True)
    en = client.get("/en").get_data(as_text=True)
    assert 'class="nav-logo"' in home
    assert 'data-adviser-strip="toggle"' in home
    assert 'aria-controls="adviser-strip"' in home
    assert 'id="nav-adviser-card"' not in home
    assert "adviser-card.js" not in home
    def _logo_tag(html):
        before, after = html.split('class="nav-logo"', 1)
        return before[before.rfind("<a"):] + 'class="nav-logo"' + after.split(">", 1)[0]

    logo = home.split('class="nav-logo"', 1)[1].split("</a>", 1)[0]
    assert 'href="/"' in _logo_tag(home) and 'href="/en"' not in _logo_tag(home)
    assert "Pedro Martins" in logo
    assert "linkedin.com" not in logo
    assert "mostrar consultores" in home
    assert "show advisers" in en
    assert 'href="/en"' in _logo_tag(en)
    assert 'href="/consultores/pedro-martins"' in home
    assert 'href="/en/advisers/pedro-martins"' in en
    assert 'href="/?consultores=1"' in home
    assert 'href="/en?consultores=1"' in en
    css = open(os.path.join(ROOT, "static", "adviser-card.css"), encoding="utf-8").read()
    js = open(os.path.join(ROOT, "static", "adviser-strip.js"), encoding="utf-8").read()
    assert "prefers-reduced-motion" in css
    assert ".adviser-card {" not in css
    assert "Escape" in js
    assert "aria-expanded" in js
    assert "preventDefault" in js
    assert "isHomePage" in js

    for path in ("/framework", "/book", "/lab", "/observatorio", "/en/observatory", "/politica-de-privacidade"):
        page = client.get(path)
        assert page.status_code == 200, path
        html = page.get_data(as_text=True)
        assert 'data-adviser-strip="toggle"' in html, path
        assert 'id="nav-adviser-card"' not in html, path
        mark = _logo_tag(html)
        if path.startswith("/en") or path == "/lab":
            assert 'href="/en"' in mark, path
        else:
            assert 'href="/"' in mark and 'href="/en"' not in mark, path
        if path.startswith("/en") or path == "/lab":
            assert 'href="/en/advisers/pedro-martins"' in html, path
            assert 'href="/en?consultores=1"' in html, path
        else:
            assert 'href="/consultores/pedro-martins"' in html, path
            assert 'href="/?consultores=1"' in html, path


def test_sitemap_lists_profiles_and_robots_hides_qr(monkeypatch):
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "training_catalog_configured", lambda: False)
    client = site.app.test_client()
    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200
    xml = sitemap.get_data(as_text=True)
    locs = set(__import__("re").findall(r"<loc>([^<]+)</loc>", xml))
    assert f"{ORIGIN}/consultores" not in locs
    assert f"{ORIGIN}/en/advisers" not in locs
    for path in (
        "/consultores/pedro-martins",
        "/en/advisers/pedro-martins",
    ):
        assert f"{ORIGIN}{path}" in locs
    assert 'hreflang="pt-PT"' in xml
    assert 'hreflang="en"' in xml
    assert 'hreflang="x-default"' in xml
    assert "/qr.png" not in xml
    assert "/qr.svg" not in xml
    assert "<lastmod>2026-12-07</lastmod>" in xml

    robots = client.get("/robots.txt").get_data(as_text=True)
    assert "Disallow: /consultores/*/qr.svg" in robots
    assert "Disallow: /consultores/*/qr.png" in robots
    assert "Disallow: /en/advisers/*/qr.svg" in robots
    assert "Disallow: /en/advisers/*/qr.png" in robots
    assert f"Sitemap: {ORIGIN}/sitemap.xml" in robots


def test_qr_content_type_header_and_payload():
    client = site.app.test_client()
    target = site.adviser_qr_target("pedro-martins", "pt")
    assert target == (
        f"{ORIGIN}/consultores/pedro-martins"
        "?utm_source=qr&utm_medium=offline&utm_campaign=cartao-digital&utm_content=pedro-martins"
    )
    en_target = site.adviser_qr_target("pedro-martins", "en")
    assert en_target.startswith(f"{ORIGIN}/en/advisers/pedro-martins?")

    svg = client.get("/consultores/pedro-martins/qr.svg")
    png = client.get("/consultores/pedro-martins/qr.png")
    en_png = client.get("/en/advisers/pedro-martins/qr.png")
    assert svg.status_code == 200
    assert png.status_code == 200
    assert svg.headers["Content-Type"].startswith("image/svg+xml")
    assert png.headers["Content-Type"].startswith("image/png")
    assert svg.headers["X-Robots-Tag"] == "noindex"
    assert png.headers["X-Robots-Tag"] == "noindex"
    assert "max-age=604800" in svg.headers["Cache-Control"]
    assert "max-age=604800" in png.headers["Cache-Control"]
    assert png.data[:8] == b"\x89PNG\r\n\x1a\n"

    expected = io.BytesIO()
    segno.make(target, error="q", boost_error=False).save(expected, kind="svg", scale=8, border=2)
    assert svg.data == expected.getvalue()
    expected_en = io.BytesIO()
    segno.make(en_target, error="q", boost_error=False).save(expected_en, kind="png", scale=8, border=2)
    assert en_png.data == expected_en.getvalue()


def test_book_uses_the_adviser_and_unknown_slug_uses_the_featured(monkeypatch):
    client = site.app.test_client()
    page = client.get("/book?consultor=pedro-martins&utm_source=qr")
    assert page.status_code == 200
    assert page.headers["Cache-Control"] == "private, no-store"
    html = page.get_data(as_text=True)
    assert "Pedro Martins" in html
    assert "Senior Adviser, AI Governance &amp; Strategy" in html
    assert "263840000000038045" in html
    assert "booking-adviser" in html

    unknown = client.get("/book?consultor=desconhecido").get_data(as_text=True)
    assert "263840000000038045" in unknown

    previous = _use_payload(monkeypatch, [_ana(), _pedro_row()])
    try:
        chosen = site.app.test_client().get("/book?consultor=ana-costa").get_data(as_text=True)
        assert "Ana Costa" in chosen
        assert "https://book.example/ana" in chosen
        assert "https://cdn.example/ana-m.jpg" in chosen
        via_advisor = site.app.test_client().get("/en/book?advisor=ana-costa").get_data(as_text=True)
        via_adviser = site.app.test_client().get("/en/book?adviser=ana-costa").get_data(as_text=True)
        assert "https://book.example/ana" in via_advisor
        assert "https://book.example/ana" in via_adviser
        assert "Senior Adviser, Risk" in via_adviser
        featured = site.app.test_client().get("/en/book").get_data(as_text=True)
        assert "https://book.example/ana" in featured
        pedro = site.app.test_client().get("/book?consultor=pedro-martins").get_data(as_text=True)
        assert "https://book.example/pedro" in pedro
    finally:
        _restore(previous)


def test_trailing_slash_still_redirects_and_keeps_the_query():
    client = site.app.test_client()
    cases = {
        "/consultores/pedro-martins/?utm_source=qr":
            "/consultores/pedro-martins?utm_source=qr",
        "/book/?consultor=pedro-martins&utm_medium=offline":
            "/book?consultor=pedro-martins&utm_medium=offline",
        "/en/book/?adviser=pedro-martins&utm_source=qr":
            "/en/book?adviser=pedro-martins&utm_source=qr",
        "/consultores/pedro-martins?lang=en": "/en/advisers/pedro-martins",
        "/en/advisers/pedro-martins?lang=pt": "/consultores/pedro-martins",
    }
    for path, target in cases.items():
        response = client.get(path)
        assert response.status_code == 301, path
        assert response.headers["Location"] == target, path
        follow = client.get(target)
        assert follow.status_code != 301, path

    listings = {
        "/consultores/": "/consultores",
        "/en/advisers/": "/en/advisers",
    }
    for path, target in listings.items():
        response = client.get(path)
        assert response.status_code == 301, path
        assert response.headers["Location"] == target, path


def test_platform_profile_redirects_qr_and_drops_out_of_the_sitemap(monkeypatch):
    ana = _ana()
    ana["profile_url"] = "https://platform.ai-gov.network/consultor/ana-costa/"
    ana["vcard_url"] = "https://platform.ai-gov.network/wp-json/aigov/v1/senior-advisers/ana-costa/vcard"
    pedro = _pedro_row()
    previous = _use_payload(monkeypatch, [ana, pedro])
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "training_catalog_configured", lambda: False)
    try:
        client = site.app.test_client()
        pt = client.get("/consultores/ana-costa")
        en = client.get("/en/advisers/ana-costa")
        assert pt.status_code == 301
        assert pt.headers["Location"] == "https://platform.ai-gov.network/consultor/ana-costa/"
        assert en.status_code == 301
        assert en.headers["Location"] == "https://platform.ai-gov.network/consultor/ana-costa/?lang=en"
        kept = client.get("/consultores/pedro-martins")
        assert kept.status_code == 200
        assert "Agendar sessão" in kept.get_data(as_text=True)

        target = site.adviser_qr_target("ana-costa", "pt")
        assert target == (
            "https://platform.ai-gov.network/consultor/ana-costa/"
            "?utm_source=qr&utm_medium=offline&utm_campaign=cartao-digital"
            "&utm_content=ana-costa"
        )
        en_target = site.adviser_qr_target("ana-costa", "en")
        assert en_target.startswith("https://platform.ai-gov.network/consultor/ana-costa/?")
        assert "lang=en" in en_target
        assert "utm_source=qr" in en_target
        assert "utm_medium=offline" in en_target
        assert "utm_campaign=cartao-digital" in en_target
        assert "utm_content=ana-costa" in en_target
        svg = client.get("/consultores/ana-costa/qr.svg")
        assert svg.status_code == 200
        expected = io.BytesIO()
        segno.make(target, error="q", boost_error=False).save(expected, kind="svg", scale=8, border=2)
        assert svg.data == expected.getvalue()

        pedro["profile_url"] = "https://www.ai-gov.network/consultores/pedro-martins"
        site.clear_senior_advisers_cache()
        monkeypatch.setattr(site, "cached_get", lambda *args, **kwargs: _Response([ana, pedro]))
        assert client.get("/consultores/pedro-martins").status_code == 200

        xml = client.get("/sitemap.xml").get_data(as_text=True)
        locs = set(__import__("re").findall(r"<loc>([^<]+)</loc>", xml))
        assert f"{ORIGIN}/consultores/ana-costa" not in locs
        assert f"{ORIGIN}/en/advisers/ana-costa" not in locs
        assert f"{ORIGIN}/consultores/pedro-martins" in locs
    finally:
        _restore(previous)


def test_article_author_links_to_the_matching_profile(monkeypatch):
    previous = _use_payload(monkeypatch, [_ana(), _pedro_row()])

    def article(author):
        return {
            "title": "Demo",
            "slug": "demo",
            "date": "2026-01-01",
            "excerpt": "",
            "content": "<p>Olá</p>",
            "tags": [],
            "image_url": "",
            "card_img": "",
            "author": author,
        }

    monkeypatch.setattr(site, "get_wp_post_by_slug", lambda slug: article({
        "id": 1,
        "name": "Pedro Martins",
        "url": site.PEDRO_LINKEDIN,
        "description": "Senior Adviser",
    }))
    try:
        html = site.app.test_client().get("/article/demo").get_data(as_text=True)
        en = site.app.test_client().get("/en/article/demo").get_data(as_text=True)
        assert 'class="author-name" href="/consultores/pedro-martins"' in html
        assert 'class="author-name" href="/en/advisers/pedro-martins"' in en

        monkeypatch.setattr(site, "get_wp_post_by_slug", lambda slug: article({
            "id": 9,
            "name": "Outro nome",
            "url": "",
            "description": "",
        }))
        by_id = site.app.test_client().get("/article/demo").get_data(as_text=True)
        assert 'class="author-name" href="/consultores/ana-costa"' in by_id
        assert 'src="https://cdn.example/ana-m.jpg"' in by_id

        monkeypatch.setattr(site, "get_wp_post_by_slug", lambda slug: article({
            "name": "Ana Costa",
            "url": "",
            "description": "",
        }))
        by_name = site.app.test_client().get("/article/demo").get_data(as_text=True)
        assert 'class="author-name" href="/consultores/ana-costa"' in by_name

        monkeypatch.setattr(site, "get_wp_post_by_slug", lambda slug: article({
            "id": 40,
            "name": "Revista",
            "url": "",
            "description": "",
        }))
        other = site.app.test_client().get("/article/demo").get_data(as_text=True)
        assert 'class="author-name"' not in other
        assert "Revista" in other
    finally:
        _restore(previous)


def _css_rules(css, selector):
    found = []
    for chunk in css.split("}"):
        head, _, body = chunk.partition("{")
        if not body:
            continue
        names = [name.strip() for name in head.split(",")]
        if selector in names:
            found.append(body)
    if not found:
        raise AssertionError(f"regra em falta: {selector}")
    return "\n".join(found)


def test_adviser_avatars_stay_navy_circles():
    card = open(os.path.join(ROOT, "static", "adviser-card.css"), encoding="utf-8").read()
    strip = open(os.path.join(ROOT, "static", "adviser-strip.css"), encoding="utf-8").read()
    article = open(os.path.join(ROOT, "templates", "article.html"), encoding="utf-8").read()
    navy = "#0B3D5C"
    photos = (
        (card, ".booking-adviser img"),
        (card, ".adviser-portrait"),
        (card, ".adviser-index img"),
        (strip, ".adv-photo"),
    )
    initials = (
        (card, ".booking-adviser .booking-adviser-initials"),
        (card, ".adviser-portrait-initials"),
        (card, ".adviser-index .adviser-card-initials"),
        (strip, ".adv-initials"),
        (article, ".author-avatar"),
    )
    for source, selector in photos:
        body = _css_rules(source, selector)
        assert f"background: {navy}" in body, selector
        assert "object-fit: cover" in body, selector
        assert "object-position: center top" in body, selector
        assert "border-radius: 50%" in body, selector
        assert "border: 0" in body, selector
    for source, selector in initials:
        body = _css_rules(source, selector)
        assert f"background: {navy}" in body, selector
        assert "border: 0" in body, selector
        assert "border-radius: 50%" in body or "border-radius: 50%" in _css_rules(
            source, ".booking-adviser-initials" if "booking" in selector else selector
        ), selector
    assert "object-position: center top" in _css_rules(article, "img.author-avatar")


def test_public_pages_have_no_qr_block():
    client = site.app.test_client()
    paths = (
        "/",
        "/en",
        "/framework",
        "/book",
        "/en/book",
        "/consultores/pedro-martins",
        "/en/advisers/pedro-martins",
        "/observatorio",
        "/lab",
    )
    for path in paths:
        page = client.get(path)
        assert page.status_code == 200, path
        html = page.get_data(as_text=True)
        assert "adviser-qr" not in html, path
        assert "qr.png" not in html, path
        assert "qr.svg" not in html, path
        assert "Cartão digital" not in html, path
        assert "Digital card" not in html, path


def test_profile_lists_the_adviser_articles_newest_first(monkeypatch):
    previous = _use_payload(monkeypatch, [_ana(), _pedro_row()])
    posts = [
        {
            "id": 3,
            "slug": "mais-antigo",
            "date": "2026-01-02T10:00:00",
            "title": {"rendered": "Artigo antigo"},
            "excerpt": {"rendered": ""},
            "link": "https://platform.example/mais-antigo",
        },
        {
            "id": 8,
            "slug": "recente-en",
            "date": "2026-06-01T10:00:00",
            "title": {"rendered": "Recent <em>piece</em>"},
            "excerpt": {"rendered": ""},
            "link": "https://platform.example/recente-en",
        },
        {
            "id": 9,
            "slug": "recente",
            "date": "2026-08-01T10:00:00",
            "title": {"rendered": "Artigo recente"},
            "excerpt": {"rendered": ""},
            "link": "https://platform.example/recente",
        },
    ]

    def fake_get(url, params=None, timeout=6):
        if "/wp/v2/posts" in url:
            assert params["order"] == "desc"
            assert params["orderby"] == "date"
            assert params["status"] == "publish"
            assert params["per_page"] == 10
            assert "id,slug,date,title,excerpt,link" == params["_fields"]
            if str(params["author"]) == "9":
                return _Response(posts)
            return _Response([])
        return _Response([_ana(), _pedro_row()])

    monkeypatch.setattr(site, "cached_get", fake_get)
    try:
        client = site.app.test_client()
        pt = client.get("/consultores/ana-costa")
        en = client.get("/en/advisers/ana-costa")
        assert pt.status_code == 200
        assert en.status_code == 200
        pt_html = pt.get_data(as_text=True)
        en_html = en.get_data(as_text=True)
        assert "Artigos publicados" in pt_html
        assert "Published articles" in en_html
        assert pt_html.index("Artigo recente") < pt_html.index("Recent piece")
        assert pt_html.index("Recent piece") < pt_html.index("Artigo antigo")
        assert 'href="/article/recente"' in pt_html
        assert 'href="/en/article/recente"' in pt_html
        assert 'href="/article/mais-antigo"' in pt_html
        assert "adviser-qr" not in pt_html
        assert "qr.png" not in en_html
        pedro = client.get("/consultores/pedro-martins").get_data(as_text=True)
        assert "Artigos publicados" not in pedro
    finally:
        _restore(previous)


def test_article_fetch_failure_keeps_the_profile(monkeypatch):
    previous = _use_payload(monkeypatch, [_ana()])

    def fake_get(url, params=None, timeout=6):
        if "/wp/v2/posts" in url:
            raise requests.ConnectionError("posts down")
        return _Response([_ana()])

    monkeypatch.setattr(site, "cached_get", fake_get)
    try:
        page = site.app.test_client().get("/consultores/ana-costa")
        assert page.status_code == 200
        html = page.get_data(as_text=True)
        assert "Ana Costa" in html
        assert "Artigos publicados" not in html
        assert "adviser-qr" not in html
    finally:
        _restore(previous)


def test_author_ids_from_the_endpoint_are_queried_together(monkeypatch):
    ana = _ana()
    ana["author_ids"] = [1, "23", 1, 0, "nope"]
    previous = _use_payload(monkeypatch, [ana])
    seen = {}

    def fake_get(url, params=None, timeout=6):
        if "/wp/v2/posts" in url:
            seen["author"] = params["author"]
            return _Response([])
        return _Response([ana])

    monkeypatch.setattr(site, "cached_get", fake_get)
    try:
        advisers = site.get_senior_advisers()
        assert advisers[0]["author_ids"] == [1, 23]
        page = site.app.test_client().get("/consultores/ana-costa")
        assert page.status_code == 200
        assert seen["author"] == "1,23"
        assert "Artigos publicados" not in page.get_data(as_text=True)
    finally:
        _restore(previous)


def test_missing_author_ids_fall_back_to_the_profile_id(monkeypatch):
    previous = _use_payload(monkeypatch, [_ana()])
    seen = {}

    def fake_get(url, params=None, timeout=6):
        if "/wp/v2/posts" in url:
            seen["author"] = params["author"]
            return _Response([])
        return _Response([_ana()])

    monkeypatch.setattr(site, "cached_get", fake_get)
    try:
        assert site.get_senior_advisers()[0]["author_ids"] == [9]
        site.app.test_client().get("/consultores/ana-costa")
        assert seen["author"] == "9"
    finally:
        _restore(previous)
