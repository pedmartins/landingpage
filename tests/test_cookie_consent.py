"""Consentimentos opcionais concedidos por omissão; «Apenas os necessários» retira-os."""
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


def _assert_consent_mode_basic(html, label):
    """O default granted precede o update de quem escolheu só os necessários, e esse update precede o gtm.js."""
    default_at = html.find("gtag('consent', 'default'")
    default_end = html.find("</script>", default_at)
    default_block = html[default_at:default_end]
    for key in ("ad_storage", "ad_user_data", "ad_personalization", "analytics_storage",
                "functionality_storage", "security_storage"):
        assert f"{key}: 'granted'" in default_block, label
    assert "'denied'" not in default_block, label
    stored_deny_at = html.find("if (initial && !initial.analytics)")
    gtm_at = html.find("https://www.googletagmanager.com/gtm.js?id=' + GTM_ID")
    banner_at = html.find("function openBanner")
    assert 0 <= default_at < stored_deny_at < gtm_at < banner_at, label
    assert "Apenas os necessários" in html, label
    assert "Necessary only" in html, label

    apply_at = html.find("function apply(analytics)")
    apply_src = html[apply_at:html.find("function closeBanner")]
    assert "loadGtm" not in apply_src, label
    assert "optionalConsent(analytics)" in apply_src, label
    assert "deleteAnalyticsCookies()" in apply_src, label
    assert "function loadGtm" not in html, label
    assert html.count("googletagmanager.com/gtm.js") == 1, label
    assert "event: 'gtm.js'" in html, label
    assert "'gtm.start':" in html, label
    assert "var GTM_ID = 'GTM-KHJLJQVL';" in html, label
    assert "GTM-5DZF35QV" not in html, label
    assert "var CONSENT_VERSION = '2026-12';" in html, label
    assert "var COOKIE = 'aigov_consent';" in html, label
    assert "event: 'cta_click'" in html, label
    # Sem <script src> estático: a injeção é a do contentor, incondicional.
    assert not re.search(r'<script[^>]+src="https://www\.googletagmanager\.com', html), label
    assert "fonts.googleapis.com/css2" not in re.sub(r"<!--.*?-->", "", html, flags=re.S), label
    assert "/static/fonts/fonts.css" in html, label
    assert "data-cookie-preferences" in html, label


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr("app.get_wp_posts", lambda **kwargs: [])
    return site.app.test_client()


@pytest.mark.parametrize("path", PAGES)
def test_gtm_loads_for_every_visitor_with_consent_default_granted(client, path):
    resp = client.get(path)
    assert resp.status_code == 200, path
    _assert_consent_mode_basic(resp.get_data(as_text=True), path)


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
        _assert_consent_mode_basic(html, label)


def test_footer_link_language(client):
    assert "Preferências de cookies" in client.get("/").get_data(as_text=True)
    assert "Cookie preferences" in client.get("/en").get_data(as_text=True)


def test_privacy_policy_lists_cookies_and_consent_basis(client):
    pt = client.get("/politica-de-privacidade").get_data(as_text=True)
    assert 'id="cookies"' in pt
    for name in ("aigov_consent", "_ga", "_ga_VDX2J2SD8M", "__cf_bm", "zccpn"):
        assert name in pt
    assert "artigo 5.º da Lei n.º 41/2004" in pt
    assert "2023/1795" in pt
    assert "A medição estatística assenta no interesse legítimo" not in pt

    en = client.get("/en/privacy-policy").get_data(as_text=True)
    assert 'id="cookies"' in en
    assert "Article 5 of Portuguese Law No. 41/2004" in en
    assert "Statistical measurement is carried out on the legitimate-interest basis" not in en


def test_font_files_exist():
    css = open(os.path.join(site.app.static_folder, "fonts", "fonts.css")).read()
    files = re.findall(r"/static/fonts/([\w.-]+\.woff2)", css)
    assert files
    for name in files:
        assert os.path.exists(os.path.join(site.app.static_folder, "fonts", name)), name


def test_banner_and_privacy_copy_stay_bilingual(client):
    home = client.get("/").get_data(as_text=True)
    en = client.get("/en").get_data(as_text=True)
    assert "Preferências de cookies" in home
    assert "Cookies de estatística" in home
    assert "Aceitar" in home and "Apenas os necessários" in home
    assert "Cookie preferences" in en
    assert "Statistics cookies" in en
    assert "Accept" in en and "Necessary only" in en

    pt = client.get("/politica-de-privacidade").get_data(as_text=True)
    en_privacy = client.get("/en/privacy-policy").get_data(as_text=True)
    assert "escolha «Apenas os necessários»" in pt
    assert "choose “Necessary only”" in en_privacy
    assert "antes de clicar em «Aceitar»" not in pt
