"""Os destaques mostram <br> como quebra e escapam o resto do HTML."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from markupsafe import Markup

import app as site


def test_lead_breaks_keeps_only_br_after_escaping():
    html = site.lead_breaks(
        'Em 2025, o CERT.PT.<br /> Segundo.<br/> Terceiro.<br> Fim <script>alert(1)</script>'
    )
    assert isinstance(html, Markup)
    assert str(html) == (
        "Em 2025, o CERT.PT.<br> Segundo.<br> Terceiro.<br> Fim "
        "&lt;script&gt;alert(1)&lt;/script&gt;"
    )
    assert "&lt;br" not in str(html)


def test_wordpress_paragraphs_become_breaks():
    rendered = (
        "<p>Em 2025, o CERT.PT registou 3864 incidentes. Pelo menos metade "
        "explorou o fator humano, sobretudo através de phishing e burlas. </p>\n"
        "<p>O risco não é abstrato: na úlltima noite de 7 de dezembro.</p>\n"
        "<p>É neste contexto que o regime jurídico responde.</p>\n"
    )
    excerpt = site.normalize_excerpt(rendered)
    assert excerpt == (
        "Em 2025, o CERT.PT registou 3864 incidentes. Pelo menos metade "
        "explorou o fator humano, sobretudo através de phishing e burlas."
        "<br>O risco não é abstrato: na úlltima noite de 7 de dezembro."
        "<br>É neste contexto que o regime jurídico responde."
    )
    html = site.lead_breaks(excerpt)
    assert "<br>" in str(html)
    assert "&lt;br" not in str(html)
    assert site.lead_plain(excerpt) == (
        "Em 2025, o CERT.PT registou 3864 incidentes. Pelo menos metade "
        "explorou o fator humano, sobretudo através de phishing e burlas. "
        "O risco não é abstrato: na úlltima noite de 7 de dezembro. "
        "É neste contexto que o regime jurídico responde."
    )


def test_lead_plain_replaces_breaks_with_a_space():
    plain = site.lead_plain("Um <br /> dois<br/>três <br> <b>quatro</b>")
    assert plain == "Um dois três <b>quatro</b>"
    assert "<br" not in plain.lower()


def test_article_page_renders_wordpress_paragraphs_as_breaks(monkeypatch):
    excerpt = site.normalize_excerpt(
        "<p>Primeiro parágrafo.<br /> Ainda o primeiro.</p>\n"
        "<p>Segundo parágrafo.</p>\n"
    )
    monkeypatch.setattr(
        site, "get_wp_post_by_slug",
        lambda slug: {
            "title": "NIS 2",
            "slug": slug,
            "excerpt": excerpt,
            "date": "2026-12-07",
            "content": "<p>Corpo</p>",
            "tags": [],
            "image_url": "",
            "card_img": "",
            "author": {},
        },
    )
    html = site.app.test_client().get("/article/nis2").get_data(as_text=True)
    assert 'class="article-excerpt">Primeiro parágrafo.<br>Ainda o primeiro.<br>Segundo parágrafo.</p>' in html
    assert 'name="description" content="Primeiro parágrafo. Ainda o primeiro. Segundo parágrafo."' in html


def test_article_lead_renders_breaks_and_meta_strips_them(monkeypatch):
    excerpt = (
        "Em 2025, o CERT.PT registou 3864 incidentes.<br /> "
        "Pelo menos metade explorou o fator humano.<br /> "
        "O regime jurídico põe a responsabilidade nos órgãos. <img src=x>"
    )
    monkeypatch.setattr(
        site, "get_wp_post_by_slug",
        lambda slug: {
            "title": "NIS 2",
            "slug": slug,
            "excerpt": excerpt,
            "date": "2026-12-07",
            "content": "<p>Corpo</p>",
            "tags": [],
            "image_url": "",
            "card_img": "",
            "author": {},
        },
    )
    client = site.app.test_client()
    html = client.get("/article/nis2-dezembro-2026").get_data(as_text=True)
    en = client.get("/en/article/nis2-dezembro-2026").get_data(as_text=True)
    for page in (html, en):
        assert 'class="article-excerpt">Em 2025, o CERT.PT registou 3864 incidentes.<br> Pelo menos metade' in page
        assert "&lt;br" not in page
        assert "&lt;img" in page
        assert 'name="description" content="Em 2025, o CERT.PT registou 3864 incidentes. Pelo menos metade explorou o fator humano. O regime jurídico põe a responsabilidade nos órgãos. &lt;img src=x&gt;"' in page
        assert 'property="og:description" content="Em 2025, o CERT.PT registou 3864 incidentes. Pelo menos metade explorou o fator humano.' in page
