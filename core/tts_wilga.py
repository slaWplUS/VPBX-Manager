"""
Lokalna synteza mowy (TTS) oparta na modelu Wilga (lion-ai/wilga) -> plik MP3.
Działa offline na CPU, jako alternatywa dla ElevenLabs w module komunikatów.

Uwaga licencyjna: model Wilga jest na licencji CC BY-NC 4.0 (tylko użytek
niekomercyjny). Model NIE jest dołączony do aplikacji – użytkownik pobiera go
z Hugging Face przyciskiem w aplikacji (download_model) do folderu ustawień.

Moduł jest niezależny od UI. Importy ciężkich bibliotek są leniwe, żeby
brak `wilga` / `lameenc` nie blokował startu reszty aplikacji.
"""
import importlib
import os
import sys
import subprocess
import threading

SAMPLE_RATE = 24000  # natywna częstotliwość próbkowania Wilgi

# Głosy polskie (opisy z karty modelu)
VOICES_PL = {
    "dorota": "Dorota – kobieta, dojrzały (domyślny)",
    "marta":  "Marta – kobieta, ciepły",
    "zosia":  "Zosia – młoda kobieta",
    "nela":   "Nela – młoda kobieta, melancholijny",
    "tomasz": "Tomasz – mężczyzna, baryton",
    "kuba":   "Kuba – młody mężczyzna",
    "jerzy":  "Jerzy – starszy mężczyzna",
}

_model = None
_model_lock = threading.Lock()


class TTSUnavailable(RuntimeError):
    """Brak wymaganych bibliotek (wilga / lameenc)."""


def _import_deps():
    try:
        import numpy as np
        import wilga
        import lameenc
    except ImportError as e:
        raise TTSUnavailable(
            f"Brak biblioteki: {e.name}.\n"
            "Zainstaluj:  pip install wilga lameenc") from e
    return np, wilga, lameenc


def ensure_dependencies() -> None:
    """Doinstalowuje brakujące pakiety (wilga, lameenc) przez pip w bieżącym środowisku."""
    try:
        _import_deps()
        return
    except TTSUnavailable:
        if getattr(sys, "frozen", False):
            raise  # w spakowanej aplikacji nie instalujemy pakietów
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "wilga", "lameenc"],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise TTSUnavailable(
            "Nie udało się zainstalować pakietów (wilga, lameenc):\n"
            + (result.stderr or result.stdout)[-400:])
    importlib.invalidate_caches()
    _import_deps()


# ── Pliki modelu w folderze aplikacji ─────────────────────────────────────────
# Model nie jest w .exe. Użytkownik pobiera go przyciskiem „Pobierz model Wilga”
# do folderu ustawień aplikacji (Windows: %APPDATA%\VPBX-Manager\wilga\pl).
MODEL_REPO = "lion-ai/wilga"
MODEL_FILES = ("pl/config.json", "pl/model.onnx")  # model.onnx ostatni: jego obecność = komplet


def model_dir() -> str:
    from core.settings import _config_dir
    return os.path.join(_config_dir(), "wilga", "pl")


def model_installed() -> bool:
    d = model_dir()
    return all(os.path.isfile(os.path.join(d, os.path.basename(f))) for f in MODEL_FILES)


def download_model(on_progress=None) -> str:
    """Pobiera model z Hugging Face do model_dir(); zwraca ścieżkę folderu.

    `on_progress(pobrane_bajty, rozmiar_lub_None)` – opcjonalny postęp.
    Pliki zapisuje najpierw jako .part, więc przerwane pobieranie nie zostawia
    uszkodzonego modelu.
    """
    import requests
    target = model_dir()
    os.makedirs(target, exist_ok=True)
    for rel in MODEL_FILES:
        url = f"https://huggingface.co/{MODEL_REPO}/resolve/main/{rel}"
        final = os.path.join(target, os.path.basename(rel))
        part = final + ".part"
        with requests.get(url, stream=True, timeout=(15, 60)) as r:
            r.raise_for_status()
            total = r.headers.get("Content-Length")
            total = int(total) if total and total.isdigit() else None
            got = 0
            with open(part, "wb") as f:
                for chunk in r.iter_content(chunk_size=256 * 1024):
                    if chunk:
                        f.write(chunk)
                        got += len(chunk)
                        if on_progress:
                            on_progress(got, total)
        os.replace(part, final)
    return target


def preload(on_status=None) -> bool:
    """Sprawdza pakiety i ładuje model, jeśli jest już pobrany.

    Niczego nie pobiera z internetu. Zwraca False, gdy modelu jeszcze nie ma
    (wtedy UI pokazuje przycisk „Pobierz model Wilga”).
    """
    say = on_status or (lambda _t: None)
    say("Sprawdzanie pakietów TTS…")
    ensure_dependencies()
    if not model_installed():
        return False
    say("Ładowanie modelu głosowego…")
    _get_model()
    return True


def _get_model():
    """Ładuje model PL z folderu aplikacji (raz na uruchomienie)."""
    global _model
    with _model_lock:
        if _model is None:
            if not model_installed():
                raise TTSUnavailable(
                    "Model Wilga nie jest pobrany. Kliknij „Pobierz model Wilga”.")
            _, wilga, _ = _import_deps()
            _model = wilga.Wilga("pl", model_dir=model_dir())
        return _model


def synthesize(text: str, voice: str = "dorota", speed: float = 1.0,
               sentence_gap: float = 0.0):
    """Zwraca tablicę float32 (mono, 24 kHz)."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Wpisz tekst do przeczytania.")
    model = _get_model()
    return model.speak(text, voice=voice, speed=speed,
                       sentence_gap=sentence_gap)


def to_mp3_bytes(audio, bitrate: int = 64, sample_rate: int = SAMPLE_RATE) -> bytes:
    """Koduje float32 mono -> MP3 (lameenc, bez zewnętrznego ffmpeg)."""
    np, _, lameenc = _import_deps()
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    enc = lameenc.Encoder()
    enc.set_bit_rate(bitrate)
    enc.set_in_sample_rate(sample_rate)
    enc.set_channels(1)
    enc.set_quality(2)
    return bytes(enc.encode(pcm.tobytes()) + enc.flush())


def generate_mp3_bytes(text: str, voice: str = "dorota", speed: float = 1.0,
                       bitrate: int = 64, sentence_gap: float = 0.0) -> bytes:
    """Zwraca gotowy plik MP3 (mono, 24 kHz) jako bajty."""
    audio = synthesize(text, voice, speed, sentence_gap)
    return to_mp3_bytes(audio, bitrate)
