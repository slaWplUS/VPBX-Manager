# VPBX Manager — budowanie wersji dla Windows

Plik `.exe` trzeba zbudować na komputerze z Windows; z Linuksa nie da się tego
zrobić.

## Wymagania

- Windows z **Pythonem 3.10–3.14 z python.org** (zawiera Tkinter).
  **Nie używaj wersji free-threading** (`python3.14t.exe`, w `py -0p` widoczna
  jako `3.14t`) — nie ma dla niej pakietów `lameenc` i `numpy`, przez co
  `pip install` kończy się błędem „No matching distribution found for lameenc”.
- Katalog projektu skopiowany na ten komputer.
- Internet do jednorazowego pobrania modelu Wilga (ok. 24 MB) przyciskiem
  **„Pobierz model Wilga”** (Komunikaty głosowe → Wilga (lokalnie)). Model
  zapisuje się w `%APPDATA%\VPBX-Manager\wilga\pl\` i potem działa offline.

## Budowanie (zalecane)

W PowerShell, w katalogu projektu:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

Skrypt sam:
1. tworzy `.venv` na zwykłym Pythonie (jeśli istniejące `.venv` jest na
   wersji free-threading, tworzy je od nowa),
2. instaluje `requirements.txt` i PyInstaller,
3. buduje program z wszystkimi potrzebnymi opcjami.

Wynik: jeden plik `dist\VPBX-Manager.exe` (ok. 85 MB).
Na inny komputer kopiujesz **tylko ten plik**. Nie trzeba instalować Pythona
ani FFmpeg. Start trwa kilka sekund dłużej niż z kodu, bo exe rozpakowuje się
do folderu tymczasowego.

Do diagnozy błędów startu zbuduj z konsolą:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1 -Console
```

## Znaczenie opcji (w `build_windows.ps1`)

| Opcja | Po co |
| --- | --- |
| `--collect-all customtkinter` | Dołącza motywy i grafiki biblioteki; bez tego okno się nie uruchomi |
| `--collect-all tkcalendar`, `--hidden-import babel.numbers` | Kalendarz w harmonogramach |
| `--collect-all keyring`, `--hidden-import keyring.backends.Windows` | Zapis hasła w Menedżerze poświadczeń Windows |
| `--collect-all truststore` | Certyfikaty systemowe Windows, także firmowego firewalla/antywirusa (`core/ssl_setup.py`) |
| `--collect-all tzdata` | Strefa czasowa Europe/Warsaw (daty w Historii, raport PDF); Windows nie ma bazy stref dla Pythona |
| `--onefile` | Jeden plik `.exe` zamiast folderu |
| `--collect-all wilga`, `--collect-all onnxruntime`, `--hidden-import lameenc`, `--hidden-import numpy` | Lokalny TTS Wilga; importowany dopiero przy użyciu, więc PyInstaller sam by go nie dołączył. Sam model nie jest w exe |
| `--add-data "assets\fonts;assets\fonts"` | Czcionka FreeSans używana w eksporcie PDF |
| `--windowed` | Ukrywa okno konsoli (pomijane przy `-Console`) |

## Różnice względem Linuksa

- **Ustawienia:** `settings.json` (login i numer, bez hasła) jest w
  `%APPDATA%\VPBX-Manager\` (Linux: `~/.config/VPBX-Manager/`), wspólnym dla
  kodu źródłowego i programu zbudowanego. Dawny plik obok programu jest
  przy pierwszym uruchomieniu kopiowany.
- **Hasło API i klucz ElevenLabs:** są w Menedżerze poświadczeń Windows
  (Panel sterowania → Menedżer poświadczeń → Poświadczenia systemu Windows,
  wpis „VPBX Manager”). Jeśli okno ustawień pokazuje ostrzeżenie o niedostępnym
  portfelu, w zbudowanym programie zabrakło biblioteki `keyring`.
- **Czcionka interfejsu:** aplikacja prosi o „DejaVu Sans”, której Windows
  domyślnie nie ma; system podstawi inną, więc wygląd będzie się nieco różnił.
- **Odsłuch komunikatów głosowych:** na Windows używa wbudowanego MCI
  (`core/win_audio.py`), bez FFmpeg. Na Linuksie potrzebny jest `ffplay`,
  `mpg123`, `cvlc` lub `mplayer`.
- **Certyfikaty HTTPS:** `core/ssl_setup.py` włącza certyfikaty systemowe
  przez `truststore`. Pakiet `pip-system-certs` nie jest już potrzebny; jeśli
  został w starym `.venv`, `ssl_setup` cofa jego podmianę (inaczej pobieranie
  modelu Wilga kończy się `RecursionError`).

## Gdy program się nie uruchamia

1. Zbuduj z `-Console` i uruchom `.exe` z PowerShell, aby zobaczyć komunikat błędu.
2. Błąd o brakującym module: dodaj `"--hidden-import", "nazwa_modułu"` do listy
   `$piArgs` w `build_windows.ps1` i zbuduj ponownie.

## Uruchomienie bez budowania

```powershell
.\.venv\Scripts\python.exe main.py
```
