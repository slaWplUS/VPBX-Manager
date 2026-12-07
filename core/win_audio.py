"""
Odtwarzanie MP3 na Windows bez zewnętrznych programów (MCI z winmm.dll).

`WinMp3Player` udaje proces z subprocess.Popen (wait / poll / terminate),
żeby moduł komunikatów mógł go używać tak samo jak ffplay.
Wszystkie polecenia MCI wysyła wątek wywołujący wait(); terminate()
tylko ustawia flagę, bo MCI nie lubi poleceń z wielu wątków.
"""
import ctypes
import itertools
import sys
import threading

_counter = itertools.count(1)


def available() -> bool:
    return sys.platform == "win32"


def _mci(command: str) -> str:
    buf = ctypes.create_unicode_buffer(256)
    err = ctypes.windll.winmm.mciSendStringW(command, buf, 255, None)
    if err:
        msg = ctypes.create_unicode_buffer(256)
        ctypes.windll.winmm.mciGetErrorStringW(err, msg, 255)
        raise RuntimeError(f"MCI: {msg.value or err}")
    return buf.value


class WinMp3Player:
    def __init__(self, path: str):
        self._path = path
        self._alias = f"vpbx_tts_{next(_counter)}"
        self._stop = threading.Event()
        self._done = threading.Event()

    def wait(self) -> int:
        """Odtwarza plik i blokuje do końca odtwarzania lub terminate()."""
        try:
            _mci(f'open "{self._path}" type mpegvideo alias {self._alias}')
            try:
                _mci(f"play {self._alias}")
                while not self._stop.wait(0.1):
                    if _mci(f"status {self._alias} mode") != "playing":
                        break
            finally:
                try:
                    _mci(f"stop {self._alias}")
                except RuntimeError:
                    pass
                _mci(f"close {self._alias}")
        finally:
            self._done.set()
        return 0

    def poll(self):
        return 0 if self._done.is_set() else None

    def terminate(self) -> None:
        self._stop.set()
