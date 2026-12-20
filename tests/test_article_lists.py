"""Listas no corpo do artigo: <ul> e <ol> partilham o mesmo ritmo visual."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import render_template

import app as site

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTICLE_TEMPLATE = os.path.join(ROOT, "templates", "article.html")

ARTICLE = {
    "slug": "demo-listas",
    "title": "Demo listas",
    "date": "2026-01-01",
    "excerpt": "",
    "content": (
        "<p>Introdução.</p>"
        "<ul><li>Ponto um</li><li>Ponto dois</li></ul>"
        "<ol class=\"wp-block-list\">"
        "<li><strong>Certificados digitais:</strong> sites e VPNs.</li>"
        "<li><strong>Equipamentos:</strong> routers e servidores.</li>"
        "<li><strong>Firmware:</strong> software interno.</li>"
        "</ol>"
        "<p>Parágrafo seguinte.</p>"
    ),
    "tags": [],
    "image_url": "",
    "author": {},
}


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


def test_article_body_ordered_lists_match_unordered_list_rhythm():
    css = open(ARTICLE_TEMPLATE, encoding="utf-8").read()

    ul = _css_rules(css, ".article-body ul")
    ol = _css_rules(css, ".article-body ol")
    ul_li = _css_rules(css, ".article-body ul li")
    ol_li = _css_rules(css, ".article-body ol li")
    ol_marker = _css_rules(css, ".article-body ol li::marker")
    ol_p = _css_rules(css, ".article-body ol li p")

    assert "margin: 0 0 1.5rem 0" in ul
    assert "margin: 0 0 1.5rem 0" in ol
    assert "list-style: decimal" in ol
    assert "padding: 0 0 0 1.5rem" in ol

    for rule in (ul_li, ol_li):
        assert "font-size: 1rem" in rule
        assert "line-height: 1.8" in rule
        assert "font-weight: 300" in rule
        assert "margin-bottom: 0.6rem" in rule
        assert "color: var(--navy)" in rule

    assert "color: var(--teal)" in ol_marker
    assert "margin-bottom: 0" in ol_p


def test_pt_and_en_article_views_include_ordered_list_styles():
    with site.app.app_context():
        pt_article = render_template("article.html", article=ARTICLE, lang="pt")
        en_article = render_template("article.html", article=ARTICLE, lang="en")

    for html, lang in ((pt_article, "pt"), (en_article, "en")):
        assert f'<html lang="{lang}">' in html
        assert ".article-body ol {" in html
        assert ".article-body ol li {" in html
        assert ".article-body ol li::marker {" in html
        assert "font-weight: 300" in html
        assert "<ol class=\"wp-block-list\">" in html
        assert "Certificados digitais" in html
        assert "Parágrafo seguinte." in html
