"""
Zapis i odczyt ustawień aplikacji (login, hasło, numer docelowy).
Plik settings.json jest w katalogu użytkownika (wspólny dla kodu i programu zbudowanego) i zawiera login oraz numer.
Hasło jest przechowywane w portfelu systemowym (core.credentials), nie w pliku.
"""
import json
import os
import shutil
import sys

from core import credentials


def _config_dir() -> str:
    """Wspólny katalog ustawień: ten sam dla uruchomienia z kodu i dla programu zbudowanego."""
    override = os.environ.get("VPBX_CONFIG_DIR")
    if override:
        return override
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "VPBX-Manager")


def _legacy_paths() -> list:
    """Dawne miejsca settings.json: obok programu i w katalogu projektu."""
    project = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found = []
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        found.append(os.path.join(exe_dir, "settings.json"))
        # dist/VPBX-Manager/ leży w katalogu projektu, w którym działał kod źródłowy
        parent = os.path.dirname(os.path.dirname(exe_dir))
        if os.path.exists(os.path.join(parent, "main.py")):
            found.append(os.path.join(parent, "settings.json"))
    else:
        found.append(os.path.join(project, "settings.json"))
    return found


def _legacy_choice(paths):
    """Dawny plik do przeniesienia: najpierw ten z wybranym numerem, potem pierwszy istniejący."""
    existing = []
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        if isinstance(data, dict):
            existing.append((path, data))
    for path, data in existing:
        if data.get("target_user"):
            return path
    return existing[0][0] if existing else None


def _get_settings_path() -> str:
    """Ścieżka settings.json w katalogu użytkownika.

    Przy pierwszym użyciu kopiuje dawny plik (obok programu / w katalogu
    projektu), więc ustawienia nie giną. Dawny plik zostaje nietknięty.
    """
    folder = _config_dir()
    path = os.path.join(folder, "settings.json")
    if not os.path.exists(path):
        legacy = _legacy_choice(_legacy_paths())
        try:
            os.makedirs(folder, exist_ok=True)
            if legacy:
                shutil.copyfile(legacy, path)
                os.chmod(path, 0o600)
        except OSError:
            pass
    return path

_DEFAULTS = {
    "username": "",
    "password": "",
    "target_user": "",
    "elevenlabs_api_key": "",
    "directory_anchors": {},
    "elevenlabs_voice_id": "JBFqnCBsd6RMkjVDRZzb",
}


def _read_file() -> dict:
    path = _get_settings_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_file(data: dict) -> None:
    with open(_get_settings_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load() -> dict:
    """Wczytuje ustawienia. Zwraca słownik z kluczami username/password/target_user.

    Hasło pochodzi z portfela systemowego. Hasło zapisane dawniej jawnie w pliku
    jest przenoszone do portfela i usuwane z pliku. Gdy portfel jest niedostępny,
    stare hasło z pliku pozostaje w użyciu i plik nie jest zmieniany.
    """
    data = _read_file()
    result = {**_DEFAULTS, **data}
    legacy = data.get("password") or ""
    if not legacy:
        result["password"] = credentials.read(credentials.API_PASSWORD)
        return result
    try:
        credentials.write(credentials.API_PASSWORD, legacy)
    except credentials.StoreError:
        return result
    try:
        _write_file({**data, "password": ""})
    except OSError:
        pass  # hasło jest już w portfelu; plik zostanie wyczyszczony przy zapisie
    return result


def save(username: str, password: str, target_user: str, **kwargs) -> bool:
    """Zapisuje login i numer do settings.json, a hasło do portfela systemowego.

    Hasło nigdy nie trafia do pliku. Zwraca False, gdy portfel jest niedostępny
    i niepuste hasło nie zostało zapamiętane.
    """
    stored = True
    try:
        credentials.write(credentials.API_PASSWORD, password)
    except credentials.StoreError:
        stored = not password
    existing = {**_DEFAULTS, **_read_file()}
    existing["username"] = username
    existing["password"] = ""
    existing["target_user"] = target_user
    for k, v in kwargs.items():
        existing[k] = v
    _write_file(existing)
    return stored


def set_value(key: str, value: str) -> None:
    """Zmienia jedną wartość w settings.json, bez ruszania pozostałych."""
    data = {**_DEFAULTS, **_read_file()}
    data[key] = value
    _write_file(data)


def _anchor_key(username: str) -> str:
    return (username or "").strip().lower().split("@")[0]


def get_anchor(username: str) -> str:
    """Numer abonenta zapamiętany jako punkt startu katalogu dla TEGO konta."""
    anchors = _read_file().get("directory_anchors")
    return anchors.get(_anchor_key(username), "") if isinstance(anchors, dict) else ""


def set_anchor(username: str, number: str) -> None:
    """Zapamiętuje punkt startu katalogu osobno dla każdego loginu (każda centrala/grupa ma inny)."""
    data = {**_DEFAULTS, **_read_file()}
    anchors = data.get("directory_anchors")
    anchors = dict(anchors) if isinstance(anchors, dict) else {}
    anchors[_anchor_key(username)] = number
    data["directory_anchors"] = anchors
    _write_file(data)
