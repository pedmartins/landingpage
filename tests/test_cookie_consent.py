"""Consentimento de cookies: nada da Google carrega antes de o visitante aceitar."""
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


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr("app.get_wp_posts", lambda **kwargs: [])
    return site.app.test_client()


@pytest.mark.parametrize("path", PAGES)
def test_no_google_request_before_consent(client, path):
    resp = client.get(path)
    assert resp.status_code == 200, path
    html = resp.get_data(as_text=True)
    # O GTM só é injetado por JavaScript depois de "Aceitar": não pode haver <script src> direto.
    assert not re.search(r'<script[^>]+src="https://www\.googletagmanager\.com', html), path
    assert "gtag('consent', 'default'" in html, path
    assert "analytics_storage: 'denied'" in html, path
    # Tipos de letra alojados no próprio sítio, sem Google Fonts.
    assert "fonts.googleapis.com/css2" not in re.sub(r"<!--.*?-->", "", html, flags=re.S), path
    assert '/static/fonts/fonts.css' in html, path
    # Ligação para retirar o consentimento no rodapé.
    assert "data-cookie-preferences" in html, path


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


def test_uses_the_ai_gov_gtm_container(client):
    html = client.get("/").get_data(as_text=True)
    assert "var GTM_ID = 'GTM-KHJLJQVL';" in html
    assert "GTM-5DZF35QV" not in html
