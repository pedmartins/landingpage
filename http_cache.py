"""Cache em memória para respostas GET externas.

Guarda JSON com TTL. Se a origem falhar e já houver uma resposta válida,
devolve essa resposta em vez de erro. Pedidos iguais em curso partilham
uma só ida à rede.
"""
import logging
import threading
import time

import requests

log = logging.getLogger(__name__)

TTL_SECONDS = 600
MAX_ENTRIES = 256

_lock = threading.Lock()
_cache = {}
_inflight = {}


class CachedResponse:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def clear():
    with _lock:
        _cache.clear()
        _inflight.clear()


def _key(url, params):
    items = tuple(sorted((params or {}).items()))
    return (url, items)


def _fresh(key, now):
    entry = _cache.get(key)
    if entry and entry["exp"] > now:
        return CachedResponse(entry["status"], entry["data"])
    return None


def _store(key, status, data, now):
    with _lock:
        if key not in _cache and len(_cache) >= MAX_ENTRIES:
            oldest = min(_cache, key=lambda item: _cache[item]["stored"])
            _cache.pop(oldest, None)
        _cache[key] = {
            "status": status,
            "data": data,
            "exp": now + TTL_SECONDS,
            "stored": now,
        }


def _stale(key):
    with _lock:
        entry = _cache.get(key)
        if not entry:
            return None
        return CachedResponse(entry["status"], entry["data"])


def cached_get(url, params=None, timeout=6):
    """GET com cache. Só guarda respostas 200 com JSON."""
    key = _key(url, params)
    now = time.monotonic()
    with _lock:
        hit = _fresh(key, now)
        if hit is not None:
            return hit
        event = _inflight.get(key)
        leader = event is None
        if leader:
            event = threading.Event()
            _inflight[key] = event

    if not leader:
        event.wait(timeout + 2)
        with _lock:
            entry = _cache.get(key)
            if entry:
                return CachedResponse(entry["status"], entry["data"])
        raise requests.RequestException(f"sem cache para {url}")

    try:
        return _fetch(url, params, timeout, key)
    finally:
        with _lock:
            _inflight.pop(key, None)
        event.set()


def _fetch(url, params, timeout, key):
    try:
        resp = requests.get(url, params=params, timeout=timeout)
    except Exception:
        stale = _stale(key)
        if stale is not None:
            log.warning("A servir cache de %s depois de falha na origem", url)
            return stale
        raise

    data = None
    if resp.status_code == 200:
        try:
            data = resp.json()
        except ValueError:
            data = None
        if data is not None:
            _store(key, 200, data, time.monotonic())
            return CachedResponse(200, data)

    stale = _stale(key)
    if stale is not None:
        log.warning("A servir cache de %s depois de HTTP %s", url, resp.status_code)
        return stale

    if data is None:
        try:
            data = resp.json()
        except ValueError:
            data = None
    return CachedResponse(resp.status_code, data)
