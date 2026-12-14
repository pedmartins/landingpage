"""O carrossel da homepage abre no cartão da framework de agentes e avança sozinho."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site


def _client(monkeypatch):
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "get_home_trainings", lambda *args, **kwargs: [])
    return site.app.test_client()


def test_agents_card_leads_the_carousel_and_advances_every_two_seconds(monkeypatch):
    client = _client(monkeypatch)
    pt = client.get("/").get_data(as_text=True)
    en = client.get("/en").get_data(as_text=True)

    for html, href, cta in (
        (pt, 'href="/framework/agentes"', "Ver a framework"),
        (en, 'href="/en/framework/agents"', "See the framework"),
    ):
        assert 'data-fw-autoplay="2000"' in html
        assert 'data-slide="agentes"' in html
        assert html.find('data-slide="agentes"') < html.find('data-slide="nis2"')
        assert href in html
        assert cta in html
        assert "ag-flow" in html
        assert "ag-arrow" in html
        assert "agentes: 1" in html
        assert 'html[data-fw="nis2"] .fw-track{ transform:translateX(-100%); }' in html
        assert "transition:transform 1.25s cubic-bezier(.22,1,.36,1)" in html
        assert "setAttribute('data-clone', '')" in html
        assert "place(count, true)" in html
