"""Consent Mode v2 + consentmanager.net (bloqueio semiautomático).

Em todas as regiões, os consentimentos opcionais ficam denied até o visitante aceitar.
"""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site

PAGES = [
    "/", "/pt", "/en", "/framework", "/en/framework", "/framework/agentes",
    "/en/framework/agents", "/observatorio", "/en/observatory", "/book", "/en/book",
    "/lab", "/politica-de-privacidade", "/en/privacy-policy", "/termos", "/en/terms",
]

ARTICLE = {
    "slug": "demo",
    "title": "Demo",
    "date": "2026-01-01",
    "excerpt": "",
    "content": "",
    "tags": [],
    "image_url": "",
    "author": {},
}

OPTIONAL = ("ad_storage", "ad_user_data", "ad_personalization", "analytics_storage")


def _consent_defaults(html):
    blocks = []
    start = 0
    while True:
        at = html.find("gtag('consent', 'default'", start)
        if at < 0:
            return blocks
        end = html.find("});", at)
        blocks.append((at, html[at:end]))
        start = end


def _assert_consent_setup(html, label):
    # Um único default, global: tudo o que é opcional fica denied, sem exceções por região.
    defaults = _consent_defaults(html)
    assert len(defaults) == 1, label
    default_at, default = defaults[0]
    for key in OPTIONAL:
        assert f"{key}: 'denied'" in default, label
    assert "'granted'" not in default.replace("functionality_storage: 'granted'", "").replace(
        "security_storage: 'granted'", ""), label
    assert "region" not in default, label
    assert "wait_for_update: 500" in default, label

    # Ordem: default -> CMP -> GTM.
    cmp_at = html.find('window.cmp_cdid="c809babd329db"')
    gtm_at = html.find("https://www.googletagmanager.com/gtm.js?id=' + GTM_ID")
    assert 0 <= default_at < cmp_at < gtm_at, label
    assert "gdprAppliesGlobally=!0" in html, label
    assert "window.cmp_langdetect = 1;" in html[:cmp_at], label

    # O aviso próprio saiu; o rodapé reabre o aviso da consentmanager.
    assert "function openBanner" not in html, label
    assert "aigov-consent" not in html, label
    assert "__cmp('showScreen')" in html, label

    assert html.count("googletagmanager.com/gtm.js") == 1, label
    assert "event: 'gtm.js'" in html, label
    assert "var GTM_ID = 'GTM-KHJLJQVL';" in html, label
    assert "event: 'cta_click'" in html, label
    assert not re.search(r'<script[^>]+src="https://www\.googletagmanager\.com', html), label
    assert "fonts.googleapis.com/css2" not in re.sub(r"<!--.*?-->", "", html, flags=re.S), label
    assert "/static/fonts/fonts.css" in html, label
    assert "data-cookie-preferences" in html, label


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr("app.get_wp_posts", lambda **kwargs: [])
    return site.app.test_client()


@pytest.mark.parametrize("path", PAGES)
def test_every_page_has_regional_defaults_cmp_and_gtm(client, path):
    resp = client.get(path)
    assert resp.status_code == 200, path
    _assert_consent_setup(resp.get_data(as_text=True), path)


def test_article_and_training_templates_use_the_same_snippet():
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
    with site.app.app_context():
        pages = {
            "article-pt": site.render_template("article.html", article=ARTICLE, lang="pt"),
            "article-en": site.render_template("article.html", article=ARTICLE, lang="en"),
            "formacao-pt": site.render_template("formacao.html", course=course, lang="pt"),
            "formacao-en": site.render_template("formacao.html", course=course, lang="en"),
        }
    for label, html in pages.items():
        _assert_consent_setup(html, label)


def test_footer_link_language(client):
    assert "Preferências de cookies" in client.get("/").get_data(as_text=True)
    assert "Cookie preferences" in client.get("/en").get_data(as_text=True)


def test_privacy_policy_lists_cookies_and_consent_basis(client):
    pt = client.get("/politica-de-privacidade").get_data(as_text=True)
    assert 'id="cookies"' in pt
    for name in ("__cmp", "consentmanager", "_ga", "_ga_VDX2J2SD8M", "__cf_bm", "zccpn"):
        assert name in pt
    assert "<code>aigov_consent</code>" not in pt
    assert "artigo 5.º da Lei n.º 41/2004" in pt
    assert "2023/1795" in pt
    assert "só ficam ativos se os aceitar" in pt
    assert "ativos por omissão" not in pt
    assert "A medição estatística assenta no interesse legítimo" not in pt

    en = client.get("/en/privacy-policy").get_data(as_text=True)
    assert 'id="cookies"' in en
    for name in ("__cmp", "consentmanager", "_ga", "__cf_bm", "zccpn"):
        assert name in en
    assert "<code>aigov_consent</code>" not in en
    assert "Article 5 of Portuguese Law No. 41/2004" in en
    assert "only switch on if you accept them" in en
    assert "on by default" not in en
    assert "Statistical measurement is carried out on the legitimate-interest basis" not in en


def test_font_files_exist():
    css = open(os.path.join(site.app.static_folder, "fonts", "fonts.css")).read()
    files = re.findall(r"/static/fonts/([\w.-]+\.woff2)", css)
    assert files
    for name in files:
        assert os.path.exists(os.path.join(site.app.static_folder, "fonts", name)), name
