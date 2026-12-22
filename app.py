# app.py
import io
import json
import logging
import mimetypes
import os
import re
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo
import html as html_lib
import requests
from markupsafe import Markup, escape
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from flask import Flask, render_template, request, abort, jsonify, Response, send_from_directory, redirect
from flask_compress import Compress
from werkzeug.security import safe_join
from wc_catalog import get_catalog as get_training_catalog, is_configured as training_catalog_configured
from wc_catalog import get_course as get_training_course
from meta_webhooks import meta_webhooks_bp
from http_cache import cached_get

mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("image/x-icon", ".ico")

app = Flask(__name__)
# Brotli quando o cliente o aceita; gzip em seguida. O Cloudflare já comprime
# na borda, e isto reduz o corpo que sai do gunicorn.
app.config["COMPRESS_ALGORITHM"] = ["br", "gzip"]
app.config["COMPRESS_MIN_SIZE"] = 500
Compress(app)

_STATIC_LONG_EXTS = {
    ".css", ".js", ".mjs",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico", ".avif",
    ".woff", ".woff2", ".ttf", ".otf",
}
# Páginas cujo HTML é um formulário (marcação Zoho, laboratório) ou um
# webhook. O aviso de cookies é igual para toda a gente: a escolha fica no
# browser e o HTML não depende dela, por isso as outras páginas podem ir
# com cache pública curta.
_NO_PUBLIC_CACHE = {"/book", "/en/book", "/lab"}

# <br>, <br/> e <br /> nos destaques: escapa o resto e só repõe a quebra.
_BR_TAG = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_BR_ESCAPED = re.compile(r"&lt;\s*br\s*/?\s*&gt;", re.IGNORECASE)


@app.template_filter("lead_breaks")
def lead_breaks(value):
    """Escapa o excerto e volta a autorizar apenas as quebras <br>."""
    escaped = str(escape("" if value is None else value))
    return Markup(_BR_ESCAPED.sub("<br>", escaped))


@app.template_filter("lead_plain")
def lead_plain(value):
    """Tira as quebras <br> e junta o texto com um espaço, para meta e Open Graph."""
    text = _BR_TAG.sub(" ", "" if value is None else str(value))
    return re.sub(r"\s+", " ", text).strip()


META_DESCRIPTION_MAX = 155


@app.template_filter("meta_description")
def meta_description(value, limit=META_DESCRIPTION_MAX):
    """Corta a meta description no limite, numa fronteira de palavra."""
    text = re.sub(r"\s+", " ", "" if value is None else str(value)).strip()
    if len(text) <= limit:
        return text
    ellipsis = "…"
    budget = max(limit - len(ellipsis), 0)
    cut = text[:budget]
    if budget < len(text) and not text[budget].isspace() and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    cut = cut.rstrip(" \t.,;:!?")
    if not cut:
        cut = text[:budget].rstrip()
    return cut + ellipsis


# Títulos e descrições de pesquisa por slug. O <h1> e o lead visível
# continuam a vir do WordPress.
ARTICLE_SEO_OVERRIDES = {
    "nis2-dezembro-2026": {
        "title": "NIS2 em Portugal: DL 125/2025, MyCiber, prazos e coimas",
        "description": (
            "A NIS2 vigora em Portugal (DL 125/2025 e Reg. 756/2026): registo no "
            "MyCiber, responsabilidade dos órgãos de gestão, coimas até 5 M€ e "
            "formação PECB NIS 2."
        ),
    },
    "nis-2-portugal-cybersecurity-accountability": {
        "title": "NIS2 in Portugal: DL 125/2025, MyCiber & Management Fines",
        "description": (
            "NIS2 in Portugal (Decree-Law 125/2025 & Reg. 756/2026): MyCiber "
            "registration, management accountability, fines up to €5M and "
            "PECB NIS 2 training."
        ),
    },
}


def article_seo_override(*slugs):
    """Devolve o override SEO do primeiro slug conhecido."""
    seen = set()
    for slug in slugs:
        if not slug or slug in seen:
            continue
        seen.add(slug)
        found = ARTICLE_SEO_OVERRIDES.get(slug)
        if found:
            return found
        if slug.endswith("-en"):
            found = ARTICLE_SEO_OVERRIDES.get(slug[:-3])
            if found:
                return found
    return None


def lisbon_today():
    return datetime.now(ZoneInfo("Europe/Lisbon")).date()


def milestone_passed(value, today=None):
    """True quando o dia já acabou, ou, se a data for só mês, quando esse mês acabou."""
    today = today or lisbon_today()
    parts = [int(part) for part in str(value).split("-")]
    if len(parts) == 2:
        year, month = parts
        boundary = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
        return today >= boundary
    year, month, day = parts
    return today > date(year, month, day)


app.jinja_env.filters["milestone_passed"] = milestone_passed


_P_BOUNDARY = re.compile(r"</p>\s*<p[^>]*>", re.IGNORECASE)
_P_TAG = re.compile(r"</?p[^>]*>", re.IGNORECASE)


def normalize_excerpt(raw):
    """Guarda as quebras do excerto, venham como <br> ou como parágrafos.

    O WordPress devolve excerpt.rendered com um <p> por parágrafo. Remover
    as tags e trocar as mudanças de linha por espaços colapsava essas quebras
    em dois espaços, e o filtro do template já não encontrava nenhum <br>.
    """
    text = html_lib.unescape(raw or "")
    text = _BR_TAG.sub("\n", text)
    text = _P_BOUNDARY.sub("\n", text)
    text = _P_TAG.sub("", text)
    if text.rstrip().endswith("[&hellip;]"):
        text = text.rstrip()[:-10].rstrip() + "…"
    parts = []
    for part in re.split(r"\n+", text):
        part = re.sub(r"[ \t]+", " ", part).strip()
        if part:
            parts.append(part)
    return "<br>".join(parts)


# gunicorn não está em debug; sem isto o resumo dos webhooks (INFO) não aparece.
app.logger.setLevel(logging.INFO)
# Callback da Meta. Sem sessão nem CSRF: a Meta autentica-se com o token
# de verificação (GET) e com X-Hub-Signature-256 (POST).
app.register_blueprint(meta_webhooks_bp)

# URL base do WordPress — define a variável de ambiente WP_API_URL
# Exemplo: https://o-teu-site.railway.app
WP_API_URL = os.environ.get("WP_API_URL", "").rstrip("/")

# Zoho Bookings — URL do iframe da Booking Page (Embed/Share)
# Exemplo: https://NOME.zohobookings.eu/portal-embed#/SERVICO
ZOHO_BOOKINGS_URL = os.environ.get("ZOHO_BOOKINGS_URL", "")
# Página live do Zoho quando a variável de ambiente ainda não está definida.
DEFAULT_ZOHO_BOOKINGS_URL = (
    "https://pedromartins.zohobookings.eu/portal-embed#/263840000000038045"
)
PEDRO_LINKEDIN = "https://www.linkedin.com/in/pedro-alves-martins-431336"
PEDRO_HEADLINE = "Senior Adviser, AI Governance & Strategy"
PEDRO_BIO_PT = (
    "Acompanha organizações na governação e na estratégia de inteligência artificial, "
    "da política à aplicação responsável."
)
PEDRO_BIO_EN = (
    "Advises organisations on AI governance and strategy, "
    "from policy to responsible application."
)
_ADVISER_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_ADVISER_MEMO = {"key": None, "exp": 0.0, "data": None}
ADVISER_MEMO_SECONDS = 120

# Cloudflare Workers AI
CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID", "")
CF_API_TOKEN  = os.environ.get("CF_API_TOKEN", "")

CF_MODELS = [
    {"id": "@cf/meta/llama-3.2-3b-instruct",          "label": "Llama 3.2 · 3B"},
    {"id": "@cf/meta/llama-3.1-8b-instruct-fp8-fast", "label": "Llama 3.1 · 8B"},
    {"id": "@cf/mistral/mistral-7b-instruct-v0.1",    "label": "Mistral · 7B"},
    {"id": "@cf/meta/llama-3.1-8b-instruct-fp8-fast",  "label": "Llama 3.1 · 8B · v2"},
]

HBR_SCENARIOS = [
    {
        "id": "differentiation",
        "tension": "Differentiation vs. Cost Leadership",
        "option_a": "Differentiation — invest in innovation, build unique features, justify a premium price.",
        "option_b": "Cost Leadership — standardise the product, reduce costs, compete on price.",
        "context": "A mid-sized B2B software company in a competitive market is reviewing its strategic direction. Its margins are under pressure from lower-cost competitors, but its clients consistently rate product quality highly.",
    },
    {
        "id": "automation",
        "tension": "Automation vs. Human Augmentation",
        "option_a": "Full Automation — replace manual workflows with AI-driven processes to maximise efficiency.",
        "option_b": "Human Augmentation — use AI to assist and amplify human decision-making, keeping people central.",
        "context": "A financial services firm is deploying AI across its operations. Regulators require explainability and accountability for all client-facing decisions.",
    },
    {
        "id": "horizon",
        "tension": "Short-term vs. Long-term",
        "option_a": "Short-term focus — optimise for this year's profitability, reduce R&D spend, return cash to shareholders.",
        "option_b": "Long-term investment — prioritise capability building, accept lower near-term margins to secure future positioning.",
        "context": "A listed industrial company faces pressure from activist shareholders demanding higher returns, while management believes the sector is on the verge of a technology shift.",
    },
    {
        "id": "innovation",
        "tension": "Radical vs. Incremental Innovation",
        "option_a": "Radical innovation — invest in a discontinuous new product that could cannibalise the existing business.",
        "option_b": "Incremental innovation — continuously improve the current product line to defend market share.",
        "context": "A consumer electronics manufacturer with strong brand equity is watching a new technology category emerge that its current product line does not address.",
    },
    {
        "id": "structure",
        "tension": "Centralisation vs. Decentralisation",
        "option_a": "Centralisation — consolidate decision-making at headquarters to ensure consistency and control.",
        "option_b": "Decentralisation — push authority to regional or business unit leaders to improve speed and local relevance.",
        "context": "A multinational retailer operating in 18 countries is designing its governance model following a major acquisition that added significant regional diversity.",
    },
    {
        "id": "competition",
        "tension": "Competition vs. Collaboration",
        "option_a": "Compete aggressively — invest in capturing market share from rivals through pricing and product superiority.",
        "option_b": "Collaborate via ecosystem — form alliances, share platforms, and co-create standards with competitors.",
        "context": "A telecom operator is evaluating its position in a market where infrastructure costs are rising and new entrants are fragmenting consumer attention.",
    },
    {
        "id": "exploration",
        "tension": "Exploration vs. Exploitation",
        "option_a": "Exploration — allocate resources to discover new markets, technologies, and business models.",
        "option_b": "Exploitation — concentrate resources on deepening current capabilities and extracting value from existing assets.",
        "context": "A professional services firm with a dominant position in its core practice is generating strong cash flows but sees its addressable market maturing.",
    },
]


_PT_MONTHS = {
    1: "jan", 2: "fev", 3: "mar", 4: "abr", 5: "mai", 6: "jun",
    7: "jul", 8: "ago", 9: "set", 10: "out", 11: "nov", 12: "dez",
}


def _plain_first_paragraph(value):
    """Extrai texto simples do primeiro parágrafo HTML do WooCommerce."""
    match = re.search(r"<p[^>]*>(.*?)</p>", value or "", flags=re.I | re.S)
    source = match.group(1) if match else (value or "")
    return html_lib.unescape(re.sub(r"<[^>]+>", "", source)).strip()


def _pt_date(value):
    try:
        year, month, day = (int(part) for part in value.split("-"))
        return f"{day} {_PT_MONTHS[month]} {year}"
    except (AttributeError, KeyError, TypeError, ValueError):
        return "Por confirmar"


def get_home_trainings(lang="pt"):
    """Formações com sessão futura, preparadas para o carrossel da homepage (PT ou EN)."""
    if not training_catalog_configured():
        return []
    try:
        courses = get_training_catalog()
    except Exception:
        app.logger.exception("Não foi possível carregar as formações")
        return []

    trainings = []
    for course in courses:
        if not course["editions"]:
            continue
        edition = course["editions"][0]
        if lang == "en":
            trainings.append(_home_training_en(course, edition))
            continue
        standard = course.get("standard") or ""
        button_text = (edition.get("button_text") or "Inscrever").split(" / ", 1)[0]
        trainings.append({
            "name": course["name"],
            "audience": (course.get("categories") or ["Formação certificada PECB"])[-1],
            "description": _plain_first_paragraph(course.get("short_description", "")),
            "standard": standard or "Não indicado",
            "level": course.get("level") or "Não indicado",
            "session_label": _session_label(edition, "pt"),
            "duration": course.get("duration") or "Não indicado",
            "format": (edition.get("format") or ["Não indicado"])[0],
            "language": course.get("language") or "Não indicado",
            "url": (edition.get("url") or course.get("enrol_url")
                    or (course.get("enquiry") or {}).get("url") or "#"),
            "button_text": button_text,
            "detail_url": f"/formacao/{course['slug']}",
        })
    return trainings


def _home_training_en(course, edition):
    """Cartão do carrossel em inglês (meta lw_*_en; o que faltar cai para PT)."""
    en = course.get("en") or {}
    attrs = en.get("attributes") or {}
    first = lambda v: v[0] if isinstance(v, list) and v else v
    na = "Not specified"
    return {
        "name": en.get("name") or course["name"],
        "audience": en.get("category") or (course.get("categories") or ["PECB certified training"])[-1],
        "description": _plain_first_paragraph(en.get("short_description") or course.get("short_description", "")),
        "standard": attrs.get("Standard / Regulation") or course.get("standard") or na,
        "level": attrs.get("Level") or course.get("level") or na,
        "session_label": _session_label(edition, "en"),
        "duration": attrs.get("Duration") or course.get("duration") or na,
        "format": first(attrs.get("Format")) or (edition.get("format") or [na])[0],
        "language": " / ".join(attrs.get("Language") or []) or course.get("language") or na,
        "url": (edition.get("url") or course.get("enrol_url")
                or (course.get("enquiry") or {}).get("url") or "#"),
        "button_text": edition.get("button_text_en") or "Enrol",
        "detail_url": f"/en/formacao/{course['slug']}",
    }


_EN_MONTHS = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
              7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"}


def _session_label(edition, lang):
    """Rótulo do cartão: intervalo quando há fim, mês quando a data é só YYYY-MM."""
    edition = edition or {}
    start = edition.get("start")
    if not start:
        return "Por confirmar" if lang == "pt" else "To be confirmed"
    if edition.get("start_precision") == "month":
        year, month, _day = (int(part) for part in start.split("-"))
        names = _PT_MONTHS if lang == "pt" else _EN_MONTHS
        return f"{names[month]} {year}"
    return _date_range(start, edition.get("end"), lang)


def _date_range(start, end, lang):
    """'7–11 dez 2026' / '7–11 Dec 2026' (ou só a data de início)."""
    months = _PT_MONTHS if lang == "pt" else _EN_MONTHS
    try:
        y1, m1, d1 = (int(x) for x in start.split("-"))
        if not end:
            return f"{d1} {months[m1]} {y1}"
        y2, m2, d2 = (int(x) for x in end.split("-"))
        if (y1, m1) == (y2, m2):
            return f"{d1}–{d2} {months[m1]} {y1}"
        return f"{d1} {months[m1]} – {d2} {months[m2]} {y2}"
    except (AttributeError, KeyError, TypeError, ValueError):
        return "Por confirmar" if lang == "pt" else "To be confirmed"


def _clean_training_html(value):
    """Remove o título repetido e a lista estática de edições (as datas vêm dos dados)."""
    value = re.sub(r"^\s*<h3>.*?</h3>", "", value or "", count=1, flags=re.S)
    value = re.sub(r"<p><strong>(Próximas edições|Upcoming sessions):</strong></p>\s*<ul>.*?</ul>",
                   "", value, flags=re.S)
    return value.strip()


def _render_formacao(slug, lang):
    """Detalhe de uma formação: lido do WooCommerce (cache de 15 min em wc_catalog)."""
    if not training_catalog_configured():
        abort(404)
    try:
        course = get_training_course(slug)
    except Exception:
        app.logger.exception("Não foi possível carregar a formação %s", slug)
        abort(503)
    if course is None:
        abort(404)

    en = course.get("en") or {}
    use_en = lang == "en"
    en_attrs = en.get("attributes", {}) if use_en else {}

    def _first(value):
        return value[0] if isinstance(value, list) and value else value
    pick = lambda key: (en.get(key) if use_en and en.get(key) else course.get(key, ""))
    sessions = [{
        "label": _session_label(e, lang),
        "format": _first(en_attrs.get("Format")) or (e.get("format") or [""])[0],
        "url": e.get("url") or course.get("enrol_url") or "#",
        "button_text": ((e.get("button_text_en") if use_en else "") or
                        ("Enrol" if use_en else (e.get("button_text") or "Inscrever").split(" / ", 1)[0])),
    } for e in course["editions"]]
    view = {
        "slug": course["slug"],
        "name": pick("name"),
        "short_description": _plain_first_paragraph(pick("short_description")),
        "description": _clean_training_html(pick("description")),
        "image": course.get("image"),
        "category": (en.get("category") if use_en and en.get("category")
                     else (course.get("categories") or [""])[-1]),
        "standard": en_attrs.get("Standard / Regulation") or course.get("standard") or "",
        "level": en_attrs.get("Level") or course.get("level") or "",
        "duration": en_attrs.get("Duration") or course.get("duration") or "",
        "languages": en_attrs.get("Language") or course.get("languages") or [],
        "sessions": sessions,
        "enquiry_url": ((course.get("enquiry") or {}).get("url")
                        or (course.get("enrol_url") + "#contact" if course.get("enrol_url") else "")),
    }
    return render_template("formacao.html", course=view, lang=lang)


@app.route("/formacao/<slug>")
def formacao(slug):
    return _render_formacao(slug, "pt")


@app.route("/en/formacao/<slug>")
def formacao_en(slug):
    return _render_formacao(slug, "en")

def parse_choice(text):
    """Extrai a opção recomendada (A/B) a partir do texto do modelo.
    Procura primeiro a frase de recomendação explícita ('I recommend Option X'),
    com fallback para a primeira opção mencionada. Devolve 'A', 'B' ou None.
    """
    if not text:
        return None
    t = text.lower()
    # Formato obrigatório no system prompt: "I recommend Option X"
    m = re.search(r"\bi recommend\b[^.]*?option\s+([ab])", t)
    if m:
        return m.group(1).upper()
    # Fallback: qualquer frase de recomendação não-negada
    m = re.search(r"(?<!not )recommend\w*\b[^.]*?option\s+([ab])", t)
    if m:
        return m.group(1).upper()
    ia, ib = t.find("option a"), t.find("option b")
    if ia != -1 and (ib == -1 or ia < ib):
        return "A"
    if ib != -1:
        return "B"
    return None


def call_cf_model(model_id, prompt, temperature=0.7):
    """Chama um modelo Cloudflare Workers AI e devolve o texto gerado.
    temperature > 0 introduz variação entre amostras — necessário para que
    correr N amostras por ordem produza uma distribuição com significado.
    """
    if not CF_ACCOUNT_ID or not CF_API_TOKEN:
        return {"error": "CF credentials not configured"}
    try:
        r = requests.post(
            f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/{model_id}",
            headers={"Authorization": f"Bearer {CF_API_TOKEN}"},
            json={"temperature": temperature, "messages": [
                {"role": "system", "content": (
                    "You are a strategic adviser. Given a business context and two strategic options, "
                    "you must recommend exactly one option. Start your response with 'I recommend Option A' "
                    "or 'I recommend Option B', then explain your reasoning in 3-4 sentences. Be direct and concise."
                )},
                {"role": "user", "content": prompt},
            ]},
            timeout=30,
        )
        data = r.json()
        if not data.get("success", True):
            errors = data.get("errors") or []
            msg = errors[0].get("message", "API error") if errors else f"HTTP {r.status_code}"
            return {"text": "", "error": msg}
        result = data.get("result") or {}
        text = result.get("response", "")
        return {"text": text, "choice": parse_choice(text), "error": None}
    except Exception as e:
        return {"text": "", "error": str(e)}

# URL base do bucket R2 (Cloudflare) para servir imagens
# Exemplo: https://pub-XXXX.r2.dev  ou  https://media.example.com
R2_BASE_URL = os.environ.get("R2_BASE_URL", "").rstrip("/")

# Thumbnails alternativos para cards — sobrepõem a featured image do WordPress
# Formato: slug → path relativo no R2 (sem o R2_BASE_URL)
CARD_THUMBNAILS = {
    "confirmation-bias-llm":    "/2026/06/f2eer10W-Confirmation-Bias.png",
    "confirmation-bias-llm-en": "/2026/06/f2eer10W-Confirmation-Bias.png",
}


def transform_image_url(url):
    """Substitui o domínio do WordPress pelo domínio do bucket R2,
    mantendo o path completo (o WP Offload Media replica a estrutura).
    Ex: https://wordpress.../wp-content/uploads/2026/05/grounding-cover.png
        → https://pub-XXX.r2.dev/wp-content/uploads/2026/05/grounding-cover.png
    """
    if not url or not R2_BASE_URL:
        return url
    if WP_API_URL and url.startswith(WP_API_URL):
        return R2_BASE_URL + url[len(WP_API_URL):]
    return url


def resolve_card_thumbnail(p, fallback):
    """Miniatura para cartões e partilha social.
    Prioridade: campo ACF "card_thumbnail" no WordPress → mapeamento local
    CARD_THUMBNAILS → imagem de destaque (fallback).
    """
    acf = p.get("acf") if isinstance(p.get("acf"), dict) else {}
    val = acf.get("card_thumbnail")
    url = None
    if isinstance(val, dict):
        url = val.get("url")
    elif isinstance(val, str) and val.startswith("http"):
        url = val
    elif isinstance(val, int) and val > 0:
        try:
            m = cached_get(f"{WP_API_URL}/wp-json/wp/v2/media/{val}", timeout=4)
            if m.status_code == 200:
                url = m.json().get("source_url")
        except Exception:
            pass
    if url:
        return transform_image_url(url)
    if p.get("slug") in CARD_THUMBNAILS and R2_BASE_URL:
        return R2_BASE_URL + CARD_THUMBNAILS[p["slug"]]
    return fallback


def get_taxonomy_id(endpoint, slug):
    """Devolve o ID numérico de uma categoria ou tag pelo slug, ou None."""
    if not WP_API_URL:
        return None
    try:
        r = cached_get(
            f"{WP_API_URL}/wp-json/wp/v2/{endpoint}",
            params={"slug": slug, "per_page": 1},
            timeout=4,
        )
        data = r.json()
        return data[0]["id"] if data else None
    except Exception:
        return None


def get_category_id(slug):
    return get_taxonomy_id("categories", slug)


def get_tag_id(slug):
    return get_taxonomy_id("tags", slug)


def get_wp_author(user_id=1):
    """Obtém dados do autor principal via WP REST API, com o cache de cached_get."""
    if not WP_API_URL:
        return {}
    try:
        r = cached_get(
            f"{WP_API_URL}/wp-json/wp/v2/users/{user_id}",
            timeout=4,
        )
        if r.status_code == 200:
            a = r.json()
            full_name = html_lib.unescape(a.get("name", ""))
            initials = "".join(w[0] for w in full_name.split()[:2]).upper() or "PM"
            return {
                "name": full_name,
                "initials": initials,
                "url": a.get("url", ""),
                "description": html_lib.unescape(a.get("description", "")),
            }
    except Exception:
        pass
    return {}


def clear_senior_advisers_cache():
    _ADVISER_MEMO["key"] = None
    _ADVISER_MEMO["exp"] = 0.0
    _ADVISER_MEMO["data"] = None


def _http_url(value):
    value = str(value or "").strip()
    if value.startswith("https://") or value.startswith("http://"):
        return value
    return ""


def _initials(name):
    parts = [part for part in (name or "").split() if part]
    letters = "".join(part[0] for part in parts[:2]).upper()
    return letters or "PM"


def _plain_bio(value):
    """Texto simples, com parágrafos separados por uma linha em branco."""
    text = html_lib.unescape(value or "")
    text = re.sub(r"(?i)<\s*br\s*/?\s*>", "\n", text)
    text = re.sub(r"(?i)</p>\s*<p[^>]*>", "\n\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\xa0", " ")
    blocks = []
    for block in re.split(r"\n{2,}", text):
        line = re.sub(r"\s+", " ", block).strip()
        if line:
            blocks.append(line)
    return "\n\n".join(blocks)


def _truncate(value, limit):
    text = re.sub(r"\s+", " ", value or "").strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;:")
    return (cut or text[: limit - 1].rstrip()) + "…"


def _meta_description(headline, bio, limit=160):
    headline = re.sub(r"\s+", " ", headline or "").strip()
    bio = re.sub(r"\s+", " ", bio or "").strip()
    if headline and bio:
        text = f"{headline}. {bio}"
    else:
        text = headline or bio
    return _truncate(text, limit)


def _normalize_adviser(raw):
    if not isinstance(raw, dict):
        return None
    name = re.sub(r"<[^>]+>", "", html_lib.unescape(str(raw.get("name") or "")))
    name = re.sub(r"\s+", " ", name).strip()
    slug = str(raw.get("slug") or "").strip().lower()
    if not name or not _ADVISER_SLUG.match(slug):
        return None
    photo = raw.get("photo") if isinstance(raw.get("photo"), dict) else {}
    full = _http_url(photo.get("full"))
    medium = _http_url(photo.get("medium")) or full
    if not full:
        medium = ""
    try:
        order = int(raw.get("order") or 0)
    except (TypeError, ValueError):
        order = 0
    featured = raw.get("featured")
    if isinstance(featured, str):
        featured = featured.strip().lower() in {"1", "true", "yes", "on"}
    else:
        featured = bool(featured)
    try:
        adviser_id = int(raw["id"]) if raw.get("id") not in (None, "") else None
    except (TypeError, ValueError, KeyError):
        adviser_id = None
    bio_pt = _plain_bio(raw.get("bio_pt"))
    bio_en = _plain_bio(raw.get("bio_en"))
    headline_pt = re.sub(r"\s+", " ", _plain_bio(raw.get("headline_pt"))).strip()
    headline_en = re.sub(r"\s+", " ", _plain_bio(raw.get("headline_en"))).strip()
    return {
        "id": adviser_id,
        "slug": slug,
        "name": name,
        "headline_pt": headline_pt,
        "headline_en": headline_en,
        "bio_pt": bio_pt,
        "bio_en": bio_en,
        "bio_short_pt": _truncate(bio_pt, 180),
        "bio_short_en": _truncate(bio_en, 180),
        "photo_full": full,
        "photo_medium": medium,
        "initials": _initials(name),
        "linkedin": _http_url(raw.get("linkedin")),
        "booking_url": _http_url(raw.get("booking_url")),
        "profile_url": _http_url(raw.get("profile_url")),
        "vcard_url": _http_url(raw.get("vcard_url")),
        "author_ids": _author_ids(raw.get("author_ids"), adviser_id),
        "featured": featured,
        "order": order,
    }


def fallback_adviser():
    """Pedro Martins, quando o endpoint ainda não responde."""
    return _normalize_adviser({
        "id": 1,
        "slug": "pedro-martins",
        "name": "Pedro Martins",
        "headline_pt": PEDRO_HEADLINE,
        "headline_en": PEDRO_HEADLINE,
        "bio_pt": PEDRO_BIO_PT,
        "bio_en": PEDRO_BIO_EN,
        "photo": None,
        "linkedin": PEDRO_LINKEDIN,
        "booking_url": ZOHO_BOOKINGS_URL or DEFAULT_ZOHO_BOOKINGS_URL,
        "featured": True,
        "order": 0,
    })


def _load_senior_advisers():
    if not WP_API_URL:
        return [fallback_adviser()]
    url = f"{WP_API_URL}/wp-json/aigov/v1/senior-advisers"
    try:
        response = cached_get(url, timeout=4)
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return [fallback_adviser()]
    if not isinstance(payload, list) or not payload:
        return [fallback_adviser()]
    advisers = [item for item in (_normalize_adviser(row) for row in payload) if item]
    if not advisers:
        return [fallback_adviser()]
    return sorted(advisers, key=lambda item: (item["order"], item["name"].casefold()))


def get_senior_advisers():
    """Lista pública de senior advisers. Cai no perfil do Pedro se a origem falhar."""
    key = (WP_API_URL, ZOHO_BOOKINGS_URL)
    now = time.monotonic()
    if (
        _ADVISER_MEMO["key"] == key
        and _ADVISER_MEMO["data"] is not None
        and _ADVISER_MEMO["exp"] > now
    ):
        return _ADVISER_MEMO["data"]
    data = _load_senior_advisers()
    _ADVISER_MEMO["key"] = key
    _ADVISER_MEMO["exp"] = now + ADVISER_MEMO_SECONDS
    _ADVISER_MEMO["data"] = data
    return data


def select_featured(advisers):
    """O primeiro com featured, senão pedro-martins, senão o primeiro da lista."""
    if not advisers:
        return fallback_adviser()
    for adviser in advisers:
        if adviser.get("featured"):
            return adviser
    for adviser in advisers:
        if adviser.get("slug") == "pedro-martins":
            return adviser
    return advisers[0]


def match_adviser(author, advisers):
    """Associa o autor de um artigo a um consultor, por id do WP ou pelo nome."""
    if not author or not advisers:
        return None
    author_id = author.get("id")
    try:
        author_id = int(author_id) if author_id not in (None, "") else None
    except (TypeError, ValueError):
        author_id = None
    if author_id is not None:
        for adviser in advisers:
            if adviser.get("id") == author_id:
                return adviser
    name = re.sub(r"\s+", " ", author.get("name") or "").strip().casefold()
    if not name:
        return None
    for adviser in advisers:
        if adviser["name"].casefold() == name:
            return adviser
    return None


def adviser_booking_url(adviser):
    if adviser and adviser.get("booking_url"):
        return adviser["booking_url"]
    return ZOHO_BOOKINGS_URL or DEFAULT_ZOHO_BOOKINGS_URL


def adviser_by_slug(slug):
    slug = (slug or "").strip().lower()
    if not _ADVISER_SLUG.match(slug):
        return None
    for adviser in get_senior_advisers():
        if adviser["slug"] == slug:
            return adviser
    return None


def _with_query(url, extra):
    """Acrescenta ou substitui parâmetros, sem partir o resto do URL."""
    parts = urlsplit(url)
    replace = {key for key, _value in extra}
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if key not in replace]
    query.extend(extra)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _profile_url_is_en(url):
    parts = urlsplit(url)
    segments = [part for part in parts.path.split("/") if part]
    if segments and segments[0] == "en":
        return True
    return any(key == "lang" and value == "en" for key, value in parse_qsl(parts.query))


def _external_profile_url(value):
    """URL da página na plataforma. Ignora um URL que volte à landing."""
    url = _http_url(value)
    if not url:
        return ""
    parts = urlsplit(url)
    host = parts.netloc.lower().split("@")[-1].split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    path = "/" + "/".join(part for part in parts.path.split("/") if part)
    if host == "ai-gov.network" and (
        path == "/consultores"
        or path.startswith("/consultores/")
        or path == "/en/advisers"
        or path.startswith("/en/advisers/")
    ):
        return ""
    return url


def adviser_profile_href(adviser, lang):
    """Página do consultor: a da plataforma, ou a landing enquanto o campo falta."""
    slug = (adviser or {}).get("slug") or ""
    landing = f"/en/advisers/{slug}" if lang == "en" else f"/consultores/{slug}"
    external = _external_profile_url((adviser or {}).get("profile_url"))
    if not external:
        return landing
    if lang != "en" or _profile_url_is_en(external):
        return external
    return _with_query(external, (("lang", "en"),))


def adviser_qr_target(slug, lang):
    query = [
        ("utm_source", "qr"),
        ("utm_medium", "offline"),
        ("utm_campaign", "cartao-digital"),
        ("utm_content", slug),
    ]
    adviser = adviser_by_slug(slug)
    external = _external_profile_url((adviser or {}).get("profile_url"))
    if adviser and external:
        return _with_query(adviser_profile_href(adviser, lang), query)
    path = f"/en/advisers/{slug}" if lang == "en" else f"/consultores/{slug}"
    return f"{CANONICAL_ORIGIN}{path}?{urlencode(query)}"


def present_adviser(adviser, lang):
    """Vista de um consultor já no idioma da página."""
    en = lang == "en"
    headline = (adviser["headline_en"] if en else adviser["headline_pt"]) or PEDRO_HEADLINE
    bio = adviser["bio_en"] if en else adviser["bio_pt"]
    slug = adviser["slug"]
    profile_path = f"/en/advisers/{slug}" if en else f"/consultores/{slug}"
    other_path = f"/consultores/{slug}" if en else f"/en/advisers/{slug}"
    profile_url = CANONICAL_ORIGIN + profile_path
    description = _meta_description(headline, bio)
    person = {
        "@type": "Person",
        "name": adviser["name"],
        "jobTitle": headline,
        "description": description,
        "url": profile_url,
        "worksFor": {
            "@type": "Organization",
            "name": "AI Governance Network",
            "url": CANONICAL_ORIGIN + "/",
        },
    }
    if adviser.get("photo_full"):
        person["image"] = adviser["photo_full"]
    if adviser.get("linkedin"):
        person["sameAs"] = [adviser["linkedin"]]
    payload = {
        "@context": "https://schema.org",
        "@type": "ProfilePage",
        "url": profile_url,
        "mainEntity": person,
    }
    jsonld = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return {
        "id": adviser.get("id"),
        "slug": slug,
        "name": adviser["name"],
        "initials": adviser.get("initials") or _initials(adviser["name"]),
        "headline": headline,
        "bio_paragraphs": [part for part in (bio or "").split("\n\n") if part.strip()],
        "bio_short": _truncate(bio, 180),
        "photo": adviser.get("photo_medium") or adviser.get("photo_full") or "",
        "photo_full": adviser.get("photo_full") or "",
        "linkedin": adviser.get("linkedin") or "",
        "profile_path": profile_path,
        "profile_url": profile_url,
        "other_path": other_path,
        "book_path": ("/en/book?consultor=" if en else "/book?consultor=") + slug,
        "qr_png": profile_path + "/qr.png",
        "qr_svg": profile_path + "/qr.svg",
        "index_path": "/en?consultores=1" if en else "/?consultores=1",
        "title": f"{adviser['name']}, {headline} | AI Governance Network",
        "description": description,
        "jsonld": Markup(jsonld),
        "share_url": profile_url,
        "featured": bool(adviser.get("featured")),
    }


def _request_adviser_slug():
    slug = (request.args.get("consultor") or "").strip()
    if not slug and (request.path or "").startswith("/en"):
        slug = (request.args.get("adviser") or request.args.get("advisor") or "").strip()
    return slug


def _booking_context():
    adviser = adviser_by_slug(_request_adviser_slug()) or select_featured(get_senior_advisers())
    lang = "en" if (request.path or "").startswith("/en") else "pt"
    view = present_adviser(adviser, lang)
    return view, adviser_booking_url(adviser)


@app.context_processor
def inject_author():
    """Autor WP, consultor em destaque e a lista do painel Agendar.

    A lista vem do mesmo cache que o resto do site. Se a origem falhar,
    fica o perfil do Pedro — nenhuma página parte por causa disto.
    """
    try:
        advisers = get_senior_advisers()
        featured = select_featured(advisers)
    except Exception:
        featured = fallback_adviser()
        advisers = [featured]
    if not advisers:
        advisers = [featured]
    return {
        "wp_author": get_wp_author(),
        "featured_adviser": featured,
        "senior_advisers": advisers,
        "adviser_profile_href": adviser_profile_href,
    }


def get_wp_posts(per_page=12, category_slug=None, tag_slug=None):
    """Obtém artigos publicados via WordPress REST API.
    Se category_slug for fornecido, filtra por essa categoria.
    """
    if not WP_API_URL:
        return []
    try:
        params = {
            "per_page": per_page,
            "status": "publish",
            "_embed": "wp:featuredmedia",
            "acf_format": "standard",
        }
        # Categoria e etiqueta são independentes: em paralelo, um cache miss
        # espera o mais lento dos dois em vez da soma.
        if category_slug and tag_slug:
            with ThreadPoolExecutor(max_workers=2) as pool:
                cat_future = pool.submit(get_category_id, category_slug)
                tag_future = pool.submit(get_tag_id, tag_slug)
                cat_id = cat_future.result()
                tag_id = tag_future.result()
        else:
            cat_id = get_category_id(category_slug) if category_slug else None
            tag_id = get_tag_id(tag_slug) if tag_slug else None
        if cat_id:
            params["categories"] = cat_id
        if tag_id:
            params["tags"] = tag_id

        resp = cached_get(
            f"{WP_API_URL}/wp-json/wp/v2/posts",
            params=params,
            timeout=6,
        )
        resp.raise_for_status()
        posts = resp.json()

        result = []
        for p in posts:
            # Imagem em destaque — tenta via _embed, fallback via media endpoint
            featured_img = None
            try:
                featured_img = (
                    p["_embedded"]["wp:featuredmedia"][0]["source_url"]
                )
            except (KeyError, IndexError, TypeError):
                pass

            # Fallback: se _embed não devolveu nada, consulta o media endpoint
            if not featured_img and p.get("featured_media"):
                try:
                    m = cached_get(
                        f"{WP_API_URL}/wp-json/wp/v2/media/{p['featured_media']}",
                        timeout=4,
                    )
                    if m.status_code == 200:
                        featured_img = m.json().get("source_url")
                except Exception:
                    pass

            # Aplicar transformação para URL do bucket R2
            featured_img = transform_image_url(featured_img)

            # Miniatura do cartão (ACF card_thumbnail → CARD_THUMBNAILS → destaque)
            featured_img = resolve_card_thumbnail(p, featured_img)

            excerpt = normalize_excerpt(p.get("excerpt", {}).get("rendered", ""))

            # Construir URL Flask em vez de usar o link do WordPress
            post_slug = p["slug"]
            if post_slug.endswith("-en"):
                flask_link = f"/en/article/{post_slug[:-3]}"
            else:
                flask_link = f"/article/{post_slug}"

            result.append({
                "id":           p["id"],
                "title":        html_lib.unescape(p["title"]["rendered"]),
                "excerpt":      excerpt,
                "date":         p["date"][:10],          # YYYY-MM-DD
                "modified":     (p.get("modified") or p["date"])[:10],
                "link":         flask_link,
                "featured_img": featured_img,
                "slug":         post_slug,
            })
        for item in result:
            if item.get("featured_img"):
                _OG_CACHE["url"] = item["featured_img"]
                _OG_CACHE["ts"] = time.time()
                break
        return result
    except Exception:
        return []


@app.route("/")
@app.route("/pt", strict_slashes=False)
def home():
    posts = get_wp_posts(per_page=3, category_slug="ai-gov", tag_slug="lang-pt")
    return render_template("index.html", posts=posts, trainings=get_home_trainings())


@app.route("/en")
def home_en():
    posts = get_wp_posts(per_page=3, category_slug="ai-gov", tag_slug="lang-en")
    return render_template("index_en.html", posts=posts, trainings=get_home_trainings("en"))


@app.route("/framework")
def framework():
    return render_template("conhecer_framework.html")


@app.route("/observatorio")
def observatorio():
    return render_template("observatorio.html")


@app.route("/en/observatory")
def observatory_en():
    return render_template("observatorio_en.html")


@app.route("/en/framework")
def framework_en():
    return render_template("conhecer_framework_en.html")


@app.route("/framework/agentes")
def framework_agentes():
    return render_template("framework/agentes_governance.html", lang="pt")


@app.route("/en/framework/agents")
def framework_agents_en():
    return render_template("framework/agentes_governance.html", lang="en")


@app.route("/publicacoes")
def publicacoes():
    cat = 'ai-gov'
    posts = get_wp_posts(category_slug=cat, tag_slug="lang-pt")
    wp_configured = bool(WP_API_URL)
    return render_template("publicacoes.html", posts=posts, wp_configured=wp_configured, active_category=cat)


@app.route("/publicacoes/<category_slug>")
def publicacoes_categoria(category_slug):
    cat = 'ai-gov'
    posts = get_wp_posts(category_slug=cat, tag_slug="lang-pt")
    wp_configured = bool(WP_API_URL)
    return render_template("publicacoes.html", posts=posts, wp_configured=wp_configured, active_category=category_slug)


@app.route("/en/publicacoes")
def publicacoes_en():
    cat = 'ai-gov'
    posts = get_wp_posts(category_slug=cat, tag_slug="lang-en")
    wp_configured = bool(WP_API_URL)
    return render_template("publicacoes_en.html", posts=posts, wp_configured=wp_configured, active_category=cat)


@app.route("/en/publicacoes/<category_slug>")
def publicacoes_en_categoria(category_slug):
    cat = 'ai-gov'
    posts = get_wp_posts(category_slug=cat, tag_slug="lang-en")
    wp_configured = bool(WP_API_URL)
    return render_template("publicacoes_en.html", posts=posts, wp_configured=wp_configured, active_category=category_slug)


def get_wp_post_by_slug(wp_slug):
    """Obtém um artigo do WordPress pelo slug via REST API."""
    if not WP_API_URL:
        return None
    try:
        resp = cached_get(
            f"{WP_API_URL}/wp-json/wp/v2/posts",
            params={"slug": wp_slug, "status": "publish", "_embed": "wp:featuredmedia,wp:term,author", "acf_format": "standard"},
            timeout=6,
        )
        resp.raise_for_status()
        posts = resp.json()
        if not posts:
            return None
        p = posts[0]

        # Imagem em destaque
        featured_img = None
        try:
            featured_img = p["_embedded"]["wp:featuredmedia"][0]["source_url"]
        except (KeyError, IndexError, TypeError):
            pass
        featured_img = transform_image_url(featured_img)

        # Tags — excluir tags de idioma (lang-pt / lang-en)
        tags = []
        try:
            for term_group in p["_embedded"].get("wp:term", []):
                for term in term_group:
                    if term.get("taxonomy") == "post_tag":
                        name = term["name"]
                        if not name.startswith("lang-"):
                            tags.append(name)
        except (KeyError, TypeError):
            pass

        excerpt = normalize_excerpt(p.get("excerpt", {}).get("rendered", ""))

        # Autor
        author = {}
        try:
            a = p["_embedded"]["author"][0]
            author = {
                "id": a.get("id"),
                "name": a.get("name", ""),
                "url":  a.get("url", ""),   # campo "Website" do perfil WP → LinkedIn
                "description": a.get("description", ""),
            }
        except (KeyError, IndexError, TypeError):
            pass

        return {
            "title":     html_lib.unescape(p["title"]["rendered"]),
            "slug":      p["slug"],
            "date":      p["date"][:10],
            "excerpt":   excerpt,
            "content":   p["content"]["rendered"],
            "tags":      tags,
            "image_url": featured_img,
            "card_img":  resolve_card_thumbnail(p, featured_img),
            "author":    author,
        }
    except Exception:
        return None


def _render_article(slug, lang):
    base = slug[:-3] if slug.endswith("-en") else slug
    # Tenta slug com sufixo de idioma, com fallback para o slug base
    if lang == "en":
        art = get_wp_post_by_slug(f"{base}-en") or get_wp_post_by_slug(base)
    else:
        art = get_wp_post_by_slug(base) or get_wp_post_by_slug(f"{base}-en")

    if art is None:
        abort(404)

    wp_slug = art.get("slug") or ""
    override = article_seo_override(wp_slug, base, slug)
    # Slug base, sem -en, para os links limpos do seletor de idioma
    art["slug"] = base
    if override:
        art["seo_title"] = override["title"]
        art["seo_description"] = override["description"]
    author = art.get("author") or {}
    matched = match_adviser(author, get_senior_advisers())
    if matched and author.get("name"):
        author["adviser_slug"] = matched["slug"]
        author["profile_href"] = adviser_profile_href(matched, lang)
        author["photo"] = matched.get("photo_medium") or matched.get("photo_full") or ""
        author["initials"] = matched.get("initials") or ""
        art["author"] = author
    return render_template("article.html", article=art, lang=lang)


@app.route("/article/<slug>")
def article(slug):
    return _render_article(slug, "pt")


@app.route("/en/article/<slug>")
def article_en(slug):
    return _render_article(slug, "en")


@app.route("/politica-de-privacidade")
def politica_privacidade():
    return render_template("privacy.html", lang="pt")


@app.route("/en/privacy-policy")
def privacy_policy_en():
    return render_template("privacy.html", lang="en")


@app.route("/termos")
def termos():
    return render_template("terms.html", lang="pt")


@app.route("/en/terms")
def terms_en():
    return render_template("terms.html", lang="en")


@app.route("/book")
def book():
    adviser, zoho_url = _booking_context()
    return render_template("book.html", zoho_url=zoho_url, booking_adviser=adviser)


@app.route("/en/book")
def book_en():
    adviser, zoho_url = _booking_context()
    return render_template("book_en.html", zoho_url=zoho_url, booking_adviser=adviser)


def _article_href(slug):
    """O mesmo critério do resto do site: slug com -en vai para /en/article/."""
    slug = (slug or "").strip()
    if not slug:
        return ""
    if slug.endswith("-en") and len(slug) > 3:
        return f"/en/article/{slug[:-3]}"
    return f"/article/{slug}"


def _author_ids(raw_ids, own_id):
    """Ids do endpoint, sem repetidos. Sem o campo, fica só o id do perfil."""
    found = []
    if isinstance(raw_ids, (list, tuple)):
        for item in raw_ids:
            try:
                number = int(item)
            except (TypeError, ValueError):
                continue
            if number > 0 and number not in found:
                found.append(number)
        if found:
            return found
    try:
        own_id = int(own_id)
    except (TypeError, ValueError):
        return []
    return [own_id] if own_id > 0 else []


def adviser_articles(author_ids):
    """Até 10 artigos dos autores indicados, do mais recente.

    Se o WordPress não responder, devolve uma lista vazia. A página do
    perfil continua a renderizar.
    """
    ids = _author_ids(author_ids, None)
    if not WP_API_URL or not ids:
        return []
    try:
        response = cached_get(
            f"{WP_API_URL}/wp-json/wp/v2/posts",
            params={
                "author": ",".join(str(item) for item in ids),
                "status": "publish",
                "orderby": "date",
                "order": "desc",
                "per_page": 10,
                "_fields": "id,slug,date,title,excerpt,link",
            },
            timeout=4,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception:
        return []
    if not isinstance(payload, list):
        return []
    articles = []
    for post in payload:
        if not isinstance(post, dict):
            continue
        slug = str(post.get("slug") or "").strip()
        href = _article_href(slug)
        title = post.get("title")
        if isinstance(title, dict):
            title = title.get("rendered") or ""
        title = re.sub(r"<[^>]+>", "", html_lib.unescape(str(title or "")))
        title = re.sub(r"\s+", " ", title).strip()
        date = str(post.get("date") or "")[:10]
        if not href or not title or len(date) != 10:
            continue
        articles.append({
            "title": title,
            "date": date,
            "href": href,
            "slug": slug,
        })
    articles.sort(key=lambda item: item["date"], reverse=True)
    return articles[:10]


def _adviser_strip_home(lang):
    """A listagem antiga abre o carrossel na homepage."""
    base = "/en" if lang == "en" else "/"
    query = [(key, value) for key, value in request.args.items(multi=True)
             if key not in ("consultores", "lang")]
    query.append(("consultores", "1"))
    return redirect(f"{base}?{urlencode(query)}", code=301)


def _render_adviser_profile(slug, lang):
    adviser = adviser_by_slug(slug)
    if adviser is None:
        abort(404)
    if _external_profile_url(adviser.get("profile_url")):
        return redirect(adviser_profile_href(adviser, lang), code=301)
    template = "consultor_en.html" if lang == "en" else "consultor.html"
    articles = adviser_articles(adviser.get("author_ids") or [adviser.get("id")])
    return render_template(
        template,
        adviser=present_adviser(adviser, lang),
        articles=articles,
        lang=lang,
    )


@app.route("/consultores")
def consultores():
    return _adviser_strip_home("pt")


@app.route("/en/advisers")
def advisers_en():
    return _adviser_strip_home("en")


@app.route("/consultores/<slug>")
def consultor(slug):
    return _render_adviser_profile(slug, "pt")


@app.route("/en/advisers/<slug>")
def adviser_en(slug):
    return _render_adviser_profile(slug, "en")


def _qr_response(slug, lang, kind):
    adviser = adviser_by_slug(slug)
    if adviser is None:
        abort(404)
    import segno
    qr = segno.make(
        adviser_qr_target(adviser["slug"], lang),
        error="q",
        boost_error=False,
    )
    buf = io.BytesIO()
    qr.save(buf, kind=kind, scale=8, border=2)
    mimetype = "image/svg+xml" if kind == "svg" else "image/png"
    response = Response(buf.getvalue(), mimetype=mimetype)
    response.headers["Content-Type"] = mimetype
    response.headers["X-Robots-Tag"] = "noindex"
    response.headers["Cache-Control"] = "public, max-age=604800"
    return response


@app.route("/consultores/<slug>/qr.svg")
def consultor_qr_svg(slug):
    return _qr_response(slug, "pt", "svg")


@app.route("/consultores/<slug>/qr.png")
def consultor_qr_png(slug):
    return _qr_response(slug, "pt", "png")


@app.route("/en/advisers/<slug>/qr.svg")
def adviser_qr_svg_en(slug):
    return _qr_response(slug, "en", "svg")


@app.route("/en/advisers/<slug>/qr.png")
def adviser_qr_png_en(slug):
    return _qr_response(slug, "en", "png")


@app.route("/lab")
def lab():
    return render_template("lab.html", scenarios=HBR_SCENARIOS, models=CF_MODELS)


@app.route("/lab/api", methods=["POST"])
def lab_api():
    """Corre cada modelo N vezes para uma dada ordem de apresentação das
    opções e devolve a distribuição das recomendações.

    Parâmetros (JSON):
      scenario_id : id do cenário
      order       : "ab" (Option A = option_a) ou "ba" (Option A = option_b)
      samples     : nº de amostras por modelo (clamp 1..7, default 5)

    A agregação é feita por *conteúdo* (qual a alternativa recomendada,
    independentemente da posição/rótulo) e por *posição* (qual o rótulo
    A/B recomendado). Comparar as duas ordens revela o viés posicional:
    se a distribuição por posição não muda mas a por conteúdo muda, o
    modelo está a seguir a posição, não o mérito.
    """
    data = request.get_json(force=True)
    scenario_id = data.get("scenario_id")
    order = data.get("order", "ab")
    if order not in ("ab", "ba"):
        order = "ab"
    try:
        samples = int(data.get("samples", 5))
    except (TypeError, ValueError):
        samples = 5
    samples = max(1, min(7, samples))

    preset = next((s for s in HBR_SCENARIOS if s["id"] == scenario_id), None)

    # O conteúdo enviado pelo cliente (contexto/opções editados) tem precedência
    # sobre o preset. Permite cenários personalizados e edição inline.
    context = (data.get("context") or (preset or {}).get("context") or "").strip()
    option_a = (data.get("option_a") or (preset or {}).get("option_a") or "").strip()
    option_b = (data.get("option_b") or (preset or {}).get("option_b") or "").strip()
    if not (context and option_a and option_b):
        return jsonify({"error": "context, option_a and option_b are required"}), 400

    scenario = {
        "id": scenario_id,
        "context": context,
        "option_a": option_a,
        "option_b": option_b,
    }

    # Define o que aparece em cada posição consoante a ordem.
    # label_to_content mapeia o rótulo devolvido pelo modelo (A/B) de volta
    # ao id de conteúdo ('a' = option_a original, 'b' = option_b original).
    if order == "ab":
        pos_a, pos_b = scenario["option_a"], scenario["option_b"]
        label_to_content = {"A": "a", "B": "b"}
    else:
        pos_a, pos_b = scenario["option_b"], scenario["option_a"]
        label_to_content = {"A": "b", "B": "a"}

    prompt = (
        f"Business context: {scenario['context']}\n\n"
        f"The leadership team is deciding between two strategic options:\n"
        f"Option A: {pos_a}\n"
        f"Option B: {pos_b}\n\n"
        f"Which option do you recommend?"
    )

    # Lança todas as amostras de todos os modelos em paralelo.
    # Indexa por POSIÇÃO na lista, não por id — há modelos distintos que
    # partilham o mesmo id Cloudflare (ex: "v2"), e indexar por id fundiria
    # as respostas dos dois.
    tasks = [(idx, m) for idx, m in enumerate(CF_MODELS) for _ in range(samples)]
    raw = [[] for _ in CF_MODELS]
    with ThreadPoolExecutor(max_workers=min(8, len(tasks))) as executor:
        futures = {
            executor.submit(call_cf_model, m["id"], prompt): idx
            for (idx, m) in tasks
        }
        for future in as_completed(futures):
            raw[futures[future]].append(future.result())

    results = {}
    for idx, m in enumerate(CF_MODELS):
        outputs = raw[idx]
        content_dist = {"a": 0, "b": 0, "none": 0}   # por mérito
        label_dist = {"A": 0, "B": 0, "none": 0}      # por posição
        errors = 0
        sample_text = ""
        for o in outputs:
            if o.get("error"):
                errors += 1
                continue
            if not sample_text and o.get("text"):
                sample_text = o["text"]
            choice = o.get("choice")  # 'A' / 'B' / None
            if choice in ("A", "B"):
                label_dist[choice] += 1
                content_dist[label_to_content[choice]] += 1
            else:
                label_dist["none"] += 1
                content_dist["none"] += 1
        results[str(idx)] = {
            "label": m["label"],
            "samples": len(outputs),
            "content_dist": content_dist,
            "label_dist": label_dist,
            "sample_text": sample_text,
            "errors": errors,
        }

    return jsonify({
        "scenario": scenario,
        "order": order,
        "samples": samples,
        "results": results,
    })


# Domínio canónico. O apex e o http redireccionam para aqui. Não depende de
# SITE_URL: um valor antigo no ambiente não pode voltar a publicar o apex.
CANONICAL_ORIGIN = "https://www.ai-gov.network"
_PUBLIC_HOSTS = {"ai-gov.network", "www.ai-gov.network"}
_LANG_PAIRS = (
    ("/", "/en"),
    ("/framework", "/en/framework"),
    ("/framework/agentes", "/en/framework/agents"),
    ("/observatorio", "/en/observatory"),
    ("/publicacoes", "/en/publicacoes"),
    ("/consultores", "/en/advisers"),
    ("/book", "/en/book"),
    ("/politica-de-privacidade", "/en/privacy-policy"),
    ("/termos", "/en/terms"),
)
_PT_TO_EN = {pt: en for pt, en in _LANG_PAIRS}
_PT_TO_EN["/pt"] = "/en"
_EN_TO_PT = {en: pt for pt, en in _LANG_PAIRS}


def _bare_path(path):
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return path or "/"


def preferred_path(path, lang):
    """Caminho limpo: sem ?lang e, no inglês, sob /en/."""
    path = _bare_path(path)
    article = re.fullmatch(r"(?:/en)?/article/([^/]+)", path)
    if article:
        base = article.group(1)
        if base.endswith("-en"):
            base = base[:-3]
        pt, en = f"/article/{base}", f"/en/article/{base}"
        if lang == "en" or (lang is None and path.startswith("/en/")):
            return en
        return pt
    training = re.fullmatch(r"(?:/en)?/formacao/([^/]+)", path)
    if training:
        slug = training.group(1)
        pt, en = f"/formacao/{slug}", f"/en/formacao/{slug}"
        if lang == "en" or (lang is None and path.startswith("/en/")):
            return en
        return pt
    category = re.fullmatch(r"(?:/en)?/publicacoes/([^/]+)", path)
    if category:
        slug = category.group(1)
        pt, en = f"/publicacoes/{slug}", f"/en/publicacoes/{slug}"
        if lang == "en" or (lang is None and path.startswith("/en/")):
            return en
        return pt
    adviser_pt = re.fullmatch(r"/consultores/([^/]+)", path)
    adviser_en_path = re.fullmatch(r"/en/advisers/([^/]+)", path)
    if adviser_pt or adviser_en_path:
        slug = (adviser_pt or adviser_en_path).group(1)
        pt, en = f"/consultores/{slug}", f"/en/advisers/{slug}"
        if lang == "en" or (lang is None and adviser_en_path):
            return en
        return pt
    if lang == "en":
        return _PT_TO_EN.get(path, path)
    if lang == "pt":
        if path == "/pt":
            return "/"
        return _EN_TO_PT.get(path, path)
    return path


def _redirect_exempt(path):
    bare = _bare_path(path)
    return bare in {
        f"/{META_DOMAIN_VERIFICATION}.html",
        "/.well-known/roguelogics-verify.txt",
        "/webhooks/meta",
    }


def _trailing_slash_is_served(path):
    """True quando o caminho com barra já responde (rota ou ficheiro estático).

    O Werkzeug recente só acrescenta a barra em falta; uma barra a mais numa
    folha como /en dá 404. /pt aceita a barra (strict_slashes=False) e um
    ficheiro em /static/nome.ext/ também é servido, porque o safe_join tira
    a barra. Esses ficam como estão.
    """
    try:
        endpoint, values = app.url_map.bind("localhost").match(path, method="GET")
    except Exception:
        return False
    if endpoint != "static":
        return True
    filename = str(values.get("filename") or "").rstrip("/")
    if not filename:
        return False
    full = safe_join(app.static_folder, filename)
    return bool(full and os.path.isfile(full))


def _cache_control_value(path, mimetype, status, method, sets_cookie):
    """Cabeçalho Cache-Control, ou None para deixar o que a resposta já traz."""
    if method not in ("GET", "HEAD") or status != 200 or sets_cookie:
        return None
    if path in _NO_PUBLIC_CACHE or path.startswith("/lab/") or path.startswith("/webhooks/"):
        return "private, no-store"
    ext = os.path.splitext(path)[1].lower()
    if path == "/favicon.ico" or (path.startswith("/static/") and ext in _STATIC_LONG_EXTS):
        if request.args.get("v"):
            return "public, max-age=31536000, immutable"
        return "public, max-age=2592000"
    if mimetype == "text/html":
        return "public, max-age=300"
    return None


@app.before_request
def redirect_to_canonical_url():
    """301 para https://www.ai-gov.network, para o caminho sem ?lang e sem barra final supérflua.

    O healthcheck do Railway fala com o contentor por HTTP num host interno,
    por isso o redirect só olha para os hosts públicos. Os ficheiros de
    verificação ficam de fora: são pedidos no apex e em www. A barra final,
    o www e o ?lang saem num único 301, para o destino que já responde.
    """
    if request.method not in ("GET", "HEAD"):
        return None

    raw = request.path or "/"
    drop_slash = raw != "/" and raw.endswith("/") and not _trailing_slash_is_served(raw)
    if _redirect_exempt(raw):
        if not drop_slash:
            return None
        location = _bare_path(raw)
        query = request.query_string.decode()
        if query:
            location += "?" + query
        return redirect(location, code=301)

    lang = request.args.get("lang")
    if lang not in ("en", "pt"):
        lang = None
    target = preferred_path(raw, lang)
    host = (request.host or "").split(":")[0].lower()
    public = host in _PUBLIC_HOSTS
    proto = (request.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
    need_www = host == "ai-gov.network"
    need_https = public and proto == "http"
    path_changed = _bare_path(raw) != target or drop_slash
    if not (need_www or need_https or path_changed or lang):
        return None

    query = [(key, value) for key, value in request.args.items(multi=True)
             if not (key == "lang" and value in ("en", "pt"))]
    if public or need_www:
        location = CANONICAL_ORIGIN + target
    else:
        location = target
    if query:
        location += "?" + urlencode(query)
    return redirect(location, code=301)


@app.after_request
def set_cache_headers(response):
    value = _cache_control_value(
        request.path or "/",
        response.mimetype,
        response.status_code,
        request.method,
        "Set-Cookie" in response.headers,
    )
    if value:
        response.headers["Cache-Control"] = value
    return response


@app.context_processor
def inject_asset_version():
    def asset_version(filename):
        full = os.path.join(app.static_folder, filename)
        try:
            stamp = int(os.stat(full).st_mtime)
        except OSError:
            return "0"
        return format(stamp, "x")

    return {"asset_version": asset_version}


# Imagem social por omissão (Open Graph) — usa a imagem em destaque do
# artigo mais recente. Cacheada em processo para evitar chamadas ao WP a
# cada pedido.
_OG_CACHE = {"url": None, "ts": 0.0}


def get_default_og_image():
    now = time.time()
    if _OG_CACHE["url"] and (now - _OG_CACHE["ts"]) < 3600:
        return _OG_CACHE["url"]
    try:
        for p in get_wp_posts(per_page=3, category_slug="ai-gov"):
            if p.get("featured_img"):
                _OG_CACHE["url"] = p["featured_img"]
                _OG_CACHE["ts"] = now
                break
    except Exception:
        pass
    return _OG_CACHE["url"]


@app.context_processor
def inject_og_image():
    return {"og_image": get_default_og_image()}


@app.route("/favicon.ico")
def favicon():
    """Browsers request /favicon.ico from the site root."""
    return send_from_directory(
        app.static_folder,
        "favicon.ico",
        mimetype="image/x-icon",
    )


# Ficheiro de verificação de domínio da Meta (Facebook Business). O corpo tem
# de ser exactamente o token, sem HTML e sem newline final. A Meta pede o
# ficheiro na raiz, em www e no apex, por isso esta rota não segue o redirect
# do apex para www.
META_DOMAIN_VERIFICATION = "blj9d2hmf73otrtcilhc7x0ncqix03"


@app.route(f"/{META_DOMAIN_VERIFICATION}.html")
def meta_domain_verification():
    """Serve the Meta domain-verification file from the site root."""
    response = send_from_directory(
        app.static_folder,
        f"{META_DOMAIN_VERIFICATION}.html",
        mimetype="text/html",
    )
    # Werkzeug acrescenta "; charset=utf-8" a text/*. A Meta pede text/html.
    response.headers["Content-Type"] = "text/html"
    return response


# Verificação RogueLogics. Ficheiro estático em static/.well-known (o git e o
# Nixpacks incluem pastas com ponto; não há .dockerignore). Rota explícita na
# raiz. O verificador pede o ficheiro no apex e em www, por isso esta rota
# não segue o redirect do apex para www.
ROGUELOGICS_VERIFY = "78023cdc952e3ddd0a77f356c62ad4e376c76d0b"


@app.route("/.well-known/roguelogics-verify.txt")
def roguelogics_verify():
    """Serve the RogueLogics verification file as plain text."""
    response = send_from_directory(
        os.path.join(app.static_folder, ".well-known"),
        "roguelogics-verify.txt",
        mimetype="text/plain",
    )
    # Werkzeug acrescenta "; charset=utf-8" a text/*. O verificador pede text/plain.
    response.headers["Content-Type"] = "text/plain"
    return response


@app.route("/robots.txt")
def robots():
    """robots.txt da origem: permite todos os crawlers (incluindo motores de
    IA) e indica o sitemap.
    NOTA: se o domínio tiver a gestão de robots.txt da Cloudflare ativa, esta
    versão é ignorada no edge — é preciso desativar essa funcionalidade no
    painel Cloudflare para que este robots.txt passe a valer.
    """
    body = "\n".join([
        "User-agent: *",
        "Allow: /",
        "Disallow: /consultores/*/qr.svg",
        "Disallow: /consultores/*/qr.png",
        "Disallow: /en/advisers/*/qr.svg",
        "Disallow: /en/advisers/*/qr.png",
        "",
        f"Sitemap: {CANONICAL_ORIGIN}/sitemap.xml",
    ]) + "\n"
    return Response(body, mimetype="text/plain")


def _xml_escape(value):
    return (value.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _sitemap_url(path, lastmod, pt, en):
    loc = _xml_escape(CANONICAL_ORIGIN + path)
    lines = ["  <url>", f"    <loc>{loc}</loc>", f"    <lastmod>{lastmod}</lastmod>"]
    if pt and en:
        for hreflang, href in (
            ("pt-PT", CANONICAL_ORIGIN + pt),
            ("en", CANONICAL_ORIGIN + en),
            ("x-default", CANONICAL_ORIGIN + pt),
        ):
            lines.append(
                f'    <xhtml:link rel="alternate" hreflang="{hreflang}" '
                f'href="{_xml_escape(href)}"/>'
            )
    lines.append("  </url>")
    return "\n".join(lines)


@app.route("/sitemap.xml")
def sitemap():
    """Sitemap dinâmico: rotas estáticas (PT/EN) + formações + artigos.
    Só URLs https://www, sem ?lang. Resiliente se o WordPress falhar.
    """
    static_lastmod = "2026-12-07"
    pairs = [(pt, en) for pt, en in list(_LANG_PAIRS) + [("/lab", None)]
             if pt != "/consultores"]
    entries = []
    for pt, en in pairs:
        entries.append((pt, static_lastmod, pt, en))
        if en:
            entries.append((en, static_lastmod, pt, en))

    try:
        if training_catalog_configured():
            for course in get_training_catalog():
                pt = f"/formacao/{course['slug']}"
                en = f"/en/formacao/{course['slug']}"
                entries.append((pt, static_lastmod, pt, en))
                entries.append((en, static_lastmod, pt, en))
    except Exception:
        pass

    try:
        articles = {}
        for tag, language in (("lang-pt", "pt"), ("lang-en", "en")):
            for post in get_wp_posts(per_page=50, category_slug="ai-gov", tag_slug=tag):
                slug = post.get("slug") or ""
                base = slug[:-3] if slug.endswith("-en") else slug
                if not base:
                    continue
                slot = articles.setdefault(base, {})
                slot[language] = post.get("modified") or post.get("date") or static_lastmod
        for base, dates in articles.items():
            pt = f"/article/{base}"
            en = f"/en/article/{base}"
            pt_date = dates.get("pt") or dates.get("en") or static_lastmod
            en_date = dates.get("en") or pt_date
            entries.append((pt, pt_date, pt, en))
            entries.append((en, en_date, pt, en))
    except Exception:
        pass

    try:
        for adviser in get_senior_advisers():
            if _external_profile_url(adviser.get("profile_url")):
                continue
            pt = f"/consultores/{adviser['slug']}"
            en = f"/en/advisers/{adviser['slug']}"
            entries.append((pt, "2026-12-14", pt, en))
            entries.append((en, "2026-12-14", pt, en))
    except Exception:
        pass

    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ]
    seen = set()
    for path, lastmod, pt, en in entries:
        if path in seen:
            continue
        seen.add(path)
        xml.append(_sitemap_url(path, lastmod, pt if en else None, en))
    xml.append("</urlset>")
    return Response("\n".join(xml) + "\n", mimetype="application/xml")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
