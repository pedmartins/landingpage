"""Marcos do carrossel ficam riscados quando a data, em Lisboa, já passou."""
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site


TODAY = date(2026, 12, 9)
LIVE = date(2026, 12, 15)

_ITEM = re.compile(
    r'<li class="tl-item([^"]*)">\s*<span class="tl-date">([^<]+)</span>\s*<span class="tl-label">([^<]*)</span>',
)


def _rows(html):
    return [
        ("is-past" in classes, label_date, text)
        for classes, label_date, text in _ITEM.findall(html)
    ]


def test_a_day_is_past_only_after_it_ends():
    assert site.milestone_passed("2026-12-08", today=TODAY) is True
    assert site.milestone_passed("2026-12-09", today=TODAY) is False
    assert site.milestone_passed("2026-12-10", today=TODAY) is False
    assert site.milestone_passed("2026-12-02", today=date(2026, 12, 2)) is False
    assert site.milestone_passed("2026-12-02", today=date(2026, 12, 3)) is True


def test_a_month_is_past_only_after_it_ends():
    assert site.milestone_passed("2025-11", today=TODAY) is True
    assert site.milestone_passed("2026-11", today=TODAY) is True
    assert site.milestone_passed("2026-12", today=TODAY) is False


def test_2_december_2026_is_past_on_15_december():
    assert site.milestone_passed("2026-12-02", today=LIVE) is True
    assert site.milestone_passed("2027-12-02", today=LIVE) is False
    assert site.lisbon_today() >= LIVE
    assert site.milestone_passed("2026-12-02") is True


def test_slides_strike_milestones_already_reached(monkeypatch):
    monkeypatch.setattr(site, "lisbon_today", lambda: TODAY)
    env = site.app.jinja_env
    nis = env.get_template("carrousel/slide_nis2.html").render()
    act = env.get_template("carrousel/slide_aiact.html").render()
    en_act = env.get_template("carrousel/slide_aiact_en.html").render()

    assert 'href="/article/ai-act-2-dezembro-marcacao-conteudos-ia"' in act
    assert 'href="/en/article/ai-act-2-dezembro-marcacao-conteudos-ia"' in en_act
    assert "simplificacao-ai-act" not in act

    assert nis.count("is-past") == 2
    assert "3 abr 2026" in nis.split("is-past")[1]
    assert "22 jun 2026" in nis.split("is-past")[2]
    assert "3 abr 2027" in nis
    assert "is-past" not in nis.split("3 abr 2027")[1]

    rows = _rows(act)
    assert [row[1] for row in rows] == [
        "7 mai 2026",
        "27 jul 2026",
        "2 dez 2026",
        "2 dez 2027",
        "2 ago 2028",
    ]
    assert [row[0] for row in rows] == [True, True, True, False, False]
    assert rows[2][2] == (
        "Marcação de conteúdos sintéticos por sistemas generativos já no mercado e novas proibições."
    )
    assert "Nov 2025" not in act

    en_rows = _rows(en_act)
    assert [row[1] for row in en_rows] == [
        "7 May 2026",
        "27 Jul 2026",
        "2 Dec 2026",
        "2 Dec 2027",
        "2 Aug 2028",
    ]
    assert [row[0] for row in en_rows] == [True, True, True, False, False]
    assert en_rows[2][2] == (
        "Labelling of synthetic content by generative systems already on the market, and new prohibitions."
    )


def test_aiact_2_december_stays_struck_on_15_december(monkeypatch):
    monkeypatch.setattr(site, "lisbon_today", lambda: LIVE)
    env = site.app.jinja_env
    act = env.get_template("carrousel/slide_aiact.html").render()
    en_act = env.get_template("carrousel/slide_aiact_en.html").render()
    assert _rows(act)[2][0] is True
    assert _rows(act)[3][0] is False
    assert _rows(en_act)[2][0] is True
    assert _rows(en_act)[3][0] is False
