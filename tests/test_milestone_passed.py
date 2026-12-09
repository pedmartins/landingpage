"""Marcos do carrossel ficam riscados quando a data, em Lisboa, já passou."""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as site


TODAY = date(2026, 12, 9)


def test_a_day_is_past_only_after_it_ends():
    assert site.milestone_passed("2026-12-08", today=TODAY) is True
    assert site.milestone_passed("2026-12-09", today=TODAY) is False
    assert site.milestone_passed("2026-12-10", today=TODAY) is False


def test_a_month_is_past_only_after_it_ends():
    assert site.milestone_passed("2025-11", today=TODAY) is True
    assert site.milestone_passed("2026-11", today=TODAY) is True
    assert site.milestone_passed("2026-12", today=TODAY) is False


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

    assert act.count("is-past") == 2
    assert "7 mai 2026" in act
    assert "27 jul 2026" in act
    assert "2 dez 2027" in act
    assert "2 ago 2028" in act
    assert "Nov 2025" not in act
