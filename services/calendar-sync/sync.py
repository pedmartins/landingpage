"""Copia os períodos ocupados de um calendário Zoho (CalDAV) para um calendário Google dedicado.

Corre uma vez e termina (serviço cron do Railway). Só copia horas: o título fica
"Ocupado" e não passam descrições, locais nem participantes.

Variáveis de ambiente:
  ZOHO_USER                    email da conta Zoho
  ZOHO_APP_PASSWORD            palavra-passe de aplicação (Zoho Accounts > Security > App Passwords)
  ZOHO_CALDAV_URL              opcional, base CalDAV (por omissão https://calendar.zoho.eu/caldav/)
  ZOHO_CALENDAR_URL            opcional, URL CalDAV de um calendário concreto (dispensa a descoberta)
  ZOHO_CALENDAR_NAME           opcional, nome do calendário a ler quando há vários
  GOOGLE_SERVICE_ACCOUNT_JSON  conteúdo do ficheiro JSON da conta de serviço
  GOOGLE_CALENDAR_ID           ID do calendário Google de destino (ex.: abc123@group.calendar.google.com)
  WINDOW_DAYS                  opcional, dias para a frente (por omissão 60)
  SYNC_ALL_DAY                 opcional, "true" para copiar eventos de dia inteiro (por omissão false)
  BUSY_LABEL                   opcional, título dos eventos copiados (por omissão "Ocupado")
  COPY_DETAILS                 opcional, "true" para copiar também título, descrição e local
                               (participantes nunca são copiados: o Google enviar-lhes-ia convites)
  DRY_RUN                      opcional, "true" para só mostrar o que faria
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import signal
import socket
import sys
import time
from datetime import date, datetime, timedelta, timezone

SOURCE_TAG = "zoho-caldav-sync"
HTTP_TIMEOUT = int(os.environ.get("HTTP_TIMEOUT", "60"))
MAX_RUNTIME = int(os.environ.get("MAX_RUNTIME", "300"))
SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
log = logging.getLogger("calendar-sync")


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None or value == "":
        raise SystemExit(f"Falta a variável de ambiente {name}")
    return value


def flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "sim"}


# ---------------------------------------------------------------- conversão

def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:  # hora "flutuante": assume UTC
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _text(comp, field: str) -> str:
    value = comp.get(field)
    return str(value).strip() if value is not None else ""


def busy_from_components(components, sync_all_day: bool, label: str, copy_details: bool = False) -> dict[str, dict]:
    """Recebe VEVENTs (icalendar) já expandidos e devolve {google_event_id: corpo do evento}."""
    busy: dict[str, dict] = {}
    for comp in components:
        if str(comp.get("STATUS", "")).upper() == "CANCELLED":
            continue
        if str(comp.get("TRANSP", "OPAQUE")).upper() == "TRANSPARENT":
            continue  # marcado como "livre" no Zoho
        if "DTSTART" not in comp:
            continue
        start = comp.decoded("DTSTART")
        if "DTEND" in comp:
            end = comp.decoded("DTEND")
        elif "DURATION" in comp:
            end = start + comp.decoded("DURATION")
        else:
            end = start if isinstance(start, datetime) else start + timedelta(days=1)

        all_day = not isinstance(start, datetime)
        if all_day and not sync_all_day:
            continue

        if all_day:
            if end <= start:
                continue
            body_start, body_end = {"date": start.isoformat()}, {"date": end.isoformat()}
            key_start = start.isoformat()
        else:
            s, e = _utc(start), _utc(end if isinstance(end, datetime) else datetime.combine(end, datetime.min.time()))
            if e <= s:
                continue
            body_start = {"dateTime": s.isoformat().replace("+00:00", "Z")}
            body_end = {"dateTime": e.isoformat().replace("+00:00", "Z")}
            key_start = body_start["dateTime"]

        uid = str(comp.get("UID", ""))
        # ID determinístico: só caracteres 0-9a-f, válidos para IDs de eventos Google
        event_id = hashlib.sha1(f"{uid}|{key_start}".encode()).hexdigest()
        body = {
            "id": event_id,
            "summary": (_text(comp, "SUMMARY") or label) if copy_details else label,
            "start": body_start,
            "end": body_end,
            "transparency": "opaque",
            "visibility": "private",
            "reminders": {"useDefault": False},
            "extendedProperties": {"private": {"source": SOURCE_TAG}},
        }
        if copy_details:
            body["description"] = _text(comp, "DESCRIPTION")
            body["location"] = _text(comp, "LOCATION")
        busy[event_id] = body
    return busy


def _same_event(a: dict, b: dict) -> bool:
    if not _same_time(a, b):
        return False
    return all((a.get(f) or "") == (b.get(f) or "") for f in ("summary", "description", "location"))


def _same_time(a: dict, b: dict) -> bool:
    def norm(t: dict):
        if "date" in t:
            return ("d", t["date"])
        return ("t", _utc(datetime.fromisoformat(t["dateTime"].replace("Z", "+00:00"))))
    return norm(a["start"]) == norm(b["start"]) and norm(a["end"]) == norm(b["end"])


def plan_changes(desired: dict[str, dict], existing: dict[str, dict]):
    """Devolve (a criar, a actualizar, a apagar)."""
    to_insert = [desired[i] for i in desired if i not in existing]
    to_update = [desired[i] for i in desired if i in existing and not _same_event(desired[i], existing[i])]
    to_delete = [i for i in existing if i not in desired]
    return to_insert, to_update, to_delete


# ---------------------------------------------------------------- Zoho

def read_zoho(start: datetime, end: datetime, sync_all_day: bool, label: str, copy_details: bool) -> dict[str, dict]:
    import caldav

    client = caldav.DAVClient(
        url=os.environ.get("ZOHO_CALDAV_URL") or "https://calendar.zoho.eu/caldav/",
        username=env("ZOHO_USER"),
        password=env("ZOHO_APP_PASSWORD"),
        timeout=HTTP_TIMEOUT,
    )
    cal_url = os.environ.get("ZOHO_CALENDAR_URL")
    if cal_url:
        calendar = client.calendar(url=cal_url)
    else:
        calendars = client.principal().calendars()
        if not calendars:
            raise SystemExit("A conta Zoho não devolveu calendários por CalDAV")
        name = os.environ.get("ZOHO_CALENDAR_NAME")
        if name:
            matches = [c for c in calendars if (c.name or "").strip().lower() == name.strip().lower()]
            if not matches:
                found = ", ".join(c.name or "?" for c in calendars)
                raise SystemExit(f"Calendário Zoho '{name}' não encontrado. Disponíveis: {found}")
            calendar = matches[0]
        else:
            calendar = calendars[0]
        log.info("Calendário Zoho: %s", calendar.name)

    t0 = time.monotonic()
    log.info("A pedir eventos ao Zoho entre %s e %s", start.date(), end.date())
    results = calendar.search(start=start, end=end, event=True, expand=True)
    log.info("Zoho respondeu em %.1fs com %d objectos", time.monotonic() - t0, len(results))
    components = [c for r in results for c in r.icalendar_instance.walk("VEVENT")]
    return busy_from_components(components, sync_all_day, label, copy_details)


# ---------------------------------------------------------------- Google

def google_service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    info = json.loads(env("GOOGLE_SERVICE_ACCOUNT_JSON"))
    creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def read_google(svc, cal_id: str, start: datetime, end: datetime) -> dict[str, dict]:
    existing, token = {}, None
    while True:
        resp = svc.events().list(
            calendarId=cal_id,
            timeMin=start.isoformat(),
            timeMax=end.isoformat(),
            privateExtendedProperty=f"source={SOURCE_TAG}",
            singleEvents=True,
            maxResults=2500,
            pageToken=token,
        ).execute()
        for ev in resp.get("items", []):
            existing[ev["id"]] = ev
        token = resp.get("nextPageToken")
        if not token:
            return existing


def apply_changes(svc, cal_id, to_insert, to_update, to_delete):
    from googleapiclient.errors import HttpError

    for body in to_insert:
        try:
            svc.events().insert(calendarId=cal_id, body=body).execute()
        except HttpError as err:
            if err.resp.status != 409:
                raise
            # o ID já existiu e foi apagado: o Google guarda-o como cancelado, por isso repõe-se
            svc.events().update(calendarId=cal_id, eventId=body["id"], body={**body, "status": "confirmed"}).execute()
    for body in to_update:
        svc.events().update(calendarId=cal_id, eventId=body["id"], body=body).execute()
    for event_id in to_delete:
        try:
            svc.events().delete(calendarId=cal_id, eventId=event_id).execute()
        except HttpError as err:
            if err.resp.status not in (404, 410):
                raise


# ---------------------------------------------------------------- main

def _timeout(signum, frame):
    raise SystemExit(f"Execução interrompida: ultrapassou {MAX_RUNTIME}s")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # O Railway não termina execuções presas e salta as seguintes enquanto uma estiver activa,
    # por isso o próprio script impõe limites.
    socket.setdefaulttimeout(HTTP_TIMEOUT)
    signal.signal(signal.SIGALRM, _timeout)
    signal.alarm(MAX_RUNTIME)
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    end = now + timedelta(days=int(os.environ.get("WINDOW_DAYS", "60")))
    label = os.environ.get("BUSY_LABEL") or "Ocupado"
    cal_id = env("GOOGLE_CALENDAR_ID")

    desired = read_zoho(now, end, flag("SYNC_ALL_DAY"), label, flag("COPY_DETAILS"))
    log.info("A ler o calendário Google")
    svc = google_service()
    existing = read_google(svc, cal_id, now, end)
    to_insert, to_update, to_delete = plan_changes(desired, existing)

    # Salvaguarda: uma leitura vazia do Zoho com muitos eventos já copiados é mais provavelmente
    # uma falha do que uma agenda vazia. Não apaga nada nesse caso.
    if not desired and len(existing) > 5 and not flag("ALLOW_EMPTY"):
        log.error("O Zoho devolveu 0 eventos e há %d bloqueios no Google. Nada foi apagado.", len(existing))
        return 2

    log.info("Zoho: %d ocupados | Google: %d existentes | criar %d, actualizar %d, apagar %d",
             len(desired), len(existing), len(to_insert), len(to_update), len(to_delete))
    if flag("DRY_RUN"):
        log.info("DRY_RUN activo: sem alterações")
        return 0
    apply_changes(svc, cal_id, to_insert, to_update, to_delete)
    log.info("Sincronização concluída")
    return 0


GOOGLE_HINTS = {
    403: "sem permissão: a Calendar API está activa no projecto, e o calendário está partilhado com o "
         "client_email da conta de serviço com 'Fazer alterações em eventos'?",
    404: "calendário não encontrado: o GOOGLE_CALENDAR_ID está certo, e o calendário está partilhado "
         "com o client_email da conta de serviço?",
}


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # mensagens legíveis para os erros mais comuns do Google
        status = getattr(getattr(exc, "resp", None), "status", None)
        if status:
            log.error("Erro %s da API do Google: %s", status, GOOGLE_HINTS.get(int(status), exc))
            sys.exit(1)
        raise
