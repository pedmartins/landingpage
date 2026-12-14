"""O carrossel da homepage abre no Observatório e avança sozinho."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site

SLIDE_ORDER = ("observatorio", "nis2", "aiact", "policy", "agentes")
TRANSFORMS = {
    "nis2": "-100%",
    "aiact": "-200%",
    "policy": "-300%",
    "agentes": "-400%",
}


def _client(monkeypatch):
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "get_home_trainings", lambda *args, **kwargs: [])
    return site.app.test_client()


def _track(html):
    start = html.find('id="fwTrack"')
    end = html.find('id="fwDots"', start)
    return html[start:end]


def test_observatorio_leads_and_agents_stays_last(monkeypatch):
    client = _client(monkeypatch)
    pt = client.get("/").get_data(as_text=True)
    en = client.get("/en").get_data(as_text=True)

    for html, href, cta in (
        (pt, 'href="/framework/agentes"', "Ver a framework"),
        (en, 'href="/en/framework/agents"', "See the framework"),
    ):
        assert 'data-fw-autoplay="2000"' in html
        assert "var allowed = { observatorio: 1, nis2: 1, aiact: 1, policy: 1, agentes: 1 };" in html
        track = _track(html)
        positions = [track.find(f'data-slide="{slide}"') for slide in SLIDE_ORDER]
        assert positions == sorted(positions)
        assert positions[0] >= 0
        assert 'html[data-fw="observatorio"]' not in html
        for slide, offset in TRANSFORMS.items():
            assert f'html[data-fw="{slide}"] .fw-track{{ transform:translateX({offset}); }}' in html
        assert href in html
        assert cta in html
        assert "ag-flow" in html
        assert "ag-arrow" in html
        assert "transition:transform 1.25s cubic-bezier(.22,1,.36,1)" in html
        assert "setAttribute('data-clone', '')" in html
        assert "place(count, true)" in html
        assert "slides[n].getAttribute('data-slide') === id" in html
