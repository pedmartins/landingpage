"""Títulos e meta descriptions de pesquisa: homepage, framework e artigos."""
import html as html_lib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site

PT_HOME_TITLE = "AIGN – AI Governance Network | Governação de IA e AI Act"
PT_HOME_DESCRIPTION = (
    "AIGN – AI Governance Network: framework e serviços de governação de IA "
    "para vantagem competitiva, com AI Act, NIS2 e formação ISO/IEC 42001."
)
EN_HOME_TITLE = "AIGN – AI Governance Network | AI Governance & EU AI Act"
EN_HOME_DESCRIPTION = (
    "AIGN – AI Governance Network: AI governance framework and services for "
    "competitive advantage, with EU AI Act, NIS2 and ISO/IEC 42001 training."
)

PT_FRAMEWORK_TITLE = "Framework de Governação de IA: AI Act e ISO/IEC 42001"
PT_FRAMEWORK_DESCRIPTION = (
    "Framework prático de governação de IA na UE: níveis de risco do AI Act, "
    "Omnibus Digital, controlos para agentes de IA e alinhamento com a ISO/IEC 42001."
)
EN_FRAMEWORK_TITLE = "EU AI Governance Framework: AI Act & ISO/IEC 42001 Guide"
EN_FRAMEWORK_DESCRIPTION = (
    "Practical EU AI governance framework: AI Act risk levels, Digital Omnibus "
    "changes, agentic AI controls and ISO/IEC 42001 alignment for EU organisations."
)

NIS2_PT_SLUG = "nis2-dezembro-2026"
NIS2_PT_TITLE = "NIS2 em Portugal: DL 125/2025, MyCiber, prazos e coimas"
NIS2_PT_DESCRIPTION = (
    "A NIS2 vigora em Portugal (DL 125/2025 e Reg. 756/2026): registo no MyCiber, "
    "responsabilidade dos órgãos de gestão, coimas até 5 M€ e formação PECB NIS 2."
)
NIS2_EN_SLUG = "nis-2-portugal-cybersecurity-accountability"
NIS2_EN_TITLE = "NIS2 in Portugal: DL 125/2025, MyCiber & Management Fines"
NIS2_EN_DESCRIPTION = (
    "NIS2 in Portugal (Decree-Law 125/2025 & Reg. 756/2026): MyCiber registration, "
    "management accountability, fines up to €5M and PECB NIS 2 training."
)

LONG_EXCERPT = (
    "Em 2025 o CERT.PT registou milhares de incidentes e o regime NIS2 passou a "
    "exigir registo, governação e reporte às entidades essenciais e importantes "
    "em Portugal, com prazos apertados e coimas elevadas para os órgãos de gestão "
    "que não cumpram as obrigações legais aplicáveis."
)
VISIBLE_TITLE = "NIS 2 em Portugal: o que muda em dezembro de 2026 para as organizações"
VISIBLE_LEAD = (
    "Lead visível do artigo, com o excerto completo do WordPress, que deve "
    "continuar no parágrafo de abertura mesmo quando a meta description é outra."
)


def _attr(html, pattern):
    match = re.search(pattern, html)
    assert match, pattern
    return html_lib.unescape(match.group(1))


def _seo(html):
    return {
        "title": _attr(html, r"<title>(.*?)</title>"),
        "description": _attr(html, r'<meta name="description" content="(.*?)">'),
        "og_title": _attr(html, r'<meta property="og:title" content="(.*?)">'),
        "og_description": _attr(html, r'<meta property="og:description" content="(.*?)">'),
        "twitter_title": _attr(html, r'<meta name="twitter:title" content="(.*?)">'),
        "twitter_description": _attr(html, r'<meta name="twitter:description" content="(.*?)">'),
    }


def _article(slug, title=VISIBLE_TITLE, excerpt=VISIBLE_LEAD):
    return {
        "title": title,
        "slug": slug,
        "excerpt": excerpt,
        "date": "2026-12-07",
        "content": "<p>Corpo</p>",
        "tags": [],
        "image_url": "",
        "card_img": "",
        "author": {},
    }


def test_home_titles_and_descriptions_include_aign_and_fit_serp_limits(monkeypatch):
    monkeypatch.setattr(site, "get_wp_posts", lambda **kwargs: [])
    monkeypatch.setattr(site, "get_home_trainings", lambda *args, **kwargs: [])
    client = site.app.test_client()
    pages = (
        ("/", PT_HOME_TITLE, PT_HOME_DESCRIPTION, "governação de IA", "AI Act"),
        ("/en", EN_HOME_TITLE, EN_HOME_DESCRIPTION, "AI governance", "EU AI Act"),
    )
    for path, title, description, governance_term, act_term in pages:
        response = client.get(path)
        assert response.status_code == 200, path
        html = response.get_data(as_text=True)
        seo = _seo(html)
        assert seo["title"] == title, path
        assert seo["og_title"] == title, path
        assert seo["twitter_title"] == title, path
        assert seo["description"] == description, path
        assert seo["og_description"] == description, path
        assert seo["twitter_description"] == description, path
        for value in seo.values():
            assert "AIGN" in value, path
            assert "AI Governance Network" in value, path
        assert governance_term in seo["description"], path
        assert act_term in seo["description"], path
        assert "Governança" not in seo["title"], path
        assert "Governança" not in seo["description"], path
        assert len(seo["title"]) <= 60, path
        assert len(seo["description"]) <= 155, path
        assert '<h1 class="hero-title">' in html, path


def test_framework_titles_and_descriptions_fit_serp_limits():
    client = site.app.test_client()
    pages = (
        ("/framework", PT_FRAMEWORK_TITLE, PT_FRAMEWORK_DESCRIPTION),
        ("/en/framework", EN_FRAMEWORK_TITLE, EN_FRAMEWORK_DESCRIPTION),
    )
    for path, title, description in pages:
        html = client.get(path).get_data(as_text=True)
        seo = _seo(html)
        assert seo["title"] == title, path
        assert seo["og_title"] == title, path
        assert seo["twitter_title"] == title, path
        assert seo["description"] == description, path
        assert seo["og_description"] == description, path
        assert seo["twitter_description"] == description, path
        assert len(seo["title"]) <= 60, path
        assert len(seo["description"]) <= 160, path


def test_nis2_article_seo_overrides_keep_visible_heading_and_lead(monkeypatch):
    posts = {
        NIS2_PT_SLUG: _article(NIS2_PT_SLUG, title=VISIBLE_TITLE, excerpt=LONG_EXCERPT),
        NIS2_EN_SLUG: _article(
            NIS2_EN_SLUG,
            title="NIS 2 in Portugal: what changes in December 2026",
            excerpt=LONG_EXCERPT,
        ),
    }
    monkeypatch.setattr(site, "get_wp_post_by_slug", lambda slug: posts.get(slug))
    client = site.app.test_client()

    cases = (
        (f"/article/{NIS2_PT_SLUG}", NIS2_PT_TITLE, NIS2_PT_DESCRIPTION, VISIBLE_TITLE),
        (f"/en/article/{NIS2_PT_SLUG}", NIS2_PT_TITLE, NIS2_PT_DESCRIPTION, VISIBLE_TITLE),
        (
            f"/en/article/{NIS2_EN_SLUG}",
            NIS2_EN_TITLE,
            NIS2_EN_DESCRIPTION,
            "NIS 2 in Portugal: what changes in December 2026",
        ),
        (
            f"/article/{NIS2_EN_SLUG}",
            NIS2_EN_TITLE,
            NIS2_EN_DESCRIPTION,
            "NIS 2 in Portugal: what changes in December 2026",
        ),
    )
    for path, title, description, heading in cases:
        response = client.get(path)
        assert response.status_code == 200, path
        html = response.get_data(as_text=True)
        seo = _seo(html)
        assert seo["title"] == title, path
        assert seo["og_title"] == title, path
        assert seo["twitter_title"] == title, path
        assert "AI Governance Network" not in seo["title"], path
        assert seo["description"] == description, path
        assert seo["og_description"] == description, path
        assert seo["twitter_description"] == description, path
        assert len(seo["title"]) <= 60, path
        assert len(seo["description"]) <= 160, path
        assert f'<h1 class="article-title">{heading}</h1>' in html, path
        assert f'class="article-excerpt">{LONG_EXCERPT}</p>' in html, path
        assert LONG_EXCERPT not in seo["description"], path


def test_articles_without_override_truncate_meta_description_at_word_boundary(monkeypatch):
    excerpt = LONG_EXCERPT
    monkeypatch.setattr(
        site, "get_wp_post_by_slug",
        lambda slug: _article(slug, title="Artigo longo", excerpt=excerpt),
    )
    html = site.app.test_client().get("/article/artigo-sem-override").get_data(as_text=True)
    seo = _seo(html)
    expected = site.meta_description(site.lead_plain(excerpt))

    assert seo["title"] == "Artigo longo — AI Governance Network"
    assert seo["og_title"] == "Artigo longo"
    assert seo["twitter_title"] == "Artigo longo"
    assert seo["description"] == expected
    assert seo["og_description"] == expected
    assert seo["twitter_description"] == expected
    assert len(expected) <= 155
    assert expected.endswith("…")
    assert excerpt.startswith(expected[:-1])
    assert excerpt[len(expected) - 1] == " "
    assert f'class="article-excerpt">{excerpt}</p>' in html
    assert '<h1 class="article-title">Artigo longo</h1>' in html


def test_meta_description_keeps_short_text_and_cuts_on_a_word():
    short = "Descrição curta, abaixo do limite."
    assert site.meta_description(short) == short

    words = "palavra " * 40
    truncated = site.meta_description(words.strip())
    assert len(truncated) <= 155
    assert truncated.endswith("…")
    assert " " not in truncated[-2:]
    assert truncated[:-1] == truncated[:-1].rstrip()
    assert words.startswith(truncated[:-1])
