"""Shared HTTP session for all API calls.

``requests.get()`` and friends open a new connection (TCP + TLS handshake) for
every call. Operations here make several calls in a row (read, write, re-read;
directory pages; one request per queue), so connections are reused instead.

The session is otherwise stateless like the plain functions it replaces:
cookies are never stored, so one account's server session cannot leak into
requests made with different credentials.
"""
import threading
from http.cookiejar import DefaultCookiePolicy

import requests
from requests import RequestException, exceptions  # noqa: F401  (re-exported)

_lock = threading.Lock()
_session = None


def session():
    global _session
    if _session is None:
        with _lock:
            if _session is None:
                created = requests.Session()
                created.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
                _session = created
    return _session


def close():
    """Drop pooled connections (e.g. on exit or after an account change)."""
    global _session
    with _lock:
        if _session is not None:
            _session.close()
            _session = None


def request(method, url, **kwargs):
    return session().request(method, url, **kwargs)


def get(url, **kwargs):
    return request('GET', url, **kwargs)


def post(url, **kwargs):
    return request('POST', url, **kwargs)


def put(url, **kwargs):
    return request('PUT', url, **kwargs)


def delete(url, **kwargs):
    return request('DELETE', url, **kwargs)
