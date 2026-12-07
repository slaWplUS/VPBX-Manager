# VPBX Manager

Aplikacja desktopowa w Pythonie i CustomTkinter do obsługi centrali VPBX przez
API BroadWorks XSI. Pozwala wybierać abonenta z katalogu grupy, zarządzać
przekierowaniami i harmonogramami, przeglądać historię połączeń oraz generować
raporty PDF i komunikaty głosowe.

Prawa część okna ma pionowy pasek przewijania, dzięki któremu dolne przyciski
pozostają dostępne także w małym oknie. Ustawienia konta otwierają się osobno. Kółko
myszy przewija listę pod kursorem, a na jej końcu — całą stronę. Menu boczne
oraz pasek zarządzanego numeru pozostają nieruchome.

Interfejs ma jasną przestrzeń roboczą, granatowe menu i akcent petrol. Lista
reguł przekierowania udostępnia wyszukiwanie oraz filtr stanu. Szczegóły reguły
pojawiają się obok tabeli w szerokim oknie, a pod nią w węższym. Kliknij
„Szczegóły” lub dwukrotnie nazwę reguły, aby je pobrać.

Pozostałe zakładki korzystają z tej samej jasnej palety. Czcionki formularzy,
tabel i kalendarzy dopasowują się do szerokości okna, także po pobraniu nowych
danych. Historia ma oddzielne wiersze filtrów i nawigacji, a dane techniczne
historii i profilu otwierają się pod listą. W komunikatach głosowych i tworzeniu
harmonogramów szczegóły operacji można rozwinąć przyciskiem.

## Instalacja i uruchomienie

Wymagane są Python 3 z Tkinter, pulpit graficzny oraz dostęp do API centrali.
Konto musi mieć uprawnienia do odczytu katalogu i obsługi wybranych usług.
Polecenia wykonuj w katalogu projektu.

### Linux / macOS

Przy pierwszym uruchomieniu:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Kolejne uruchomienia:

```sh
.venv/bin/python main.py
```

Jeśli Python nie ma Tkinter, doinstaluj go dla używanej wersji Pythona.
Na Debianie/Ubuntu służy do tego pakiet `python3-tk`; tworzenie środowiska może
również wymagać `python3-venv`.

### Windows — PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Przy kolejnych uruchomieniach wystarczy ostatnie polecenie. Aktywacja środowiska
nie jest potrzebna. Po aktualizacji zależności ponów instalację z
`requirements.txt`, a po zmianach kodu zamknij aplikację i uruchom ją ponownie.

## Budowanie programu `.exe` (Windows)

Plik `.exe` buduje się na komputerze z Windows (z Linuksa się nie da).
Potrzebny jest zwykły Python 3.10–3.14 z [python.org](https://www.python.org/downloads/windows/).
Nie używaj wersji free-threading (`3.14t`), bo nie ma dla niej pakietów
`lameenc` i `numpy`.

1. Otwórz PowerShell w katalogu projektu.
2. Uruchom skrypt budowania:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
   ```

   Skrypt sam tworzy `.venv`, instaluje `requirements.txt` i PyInstaller,
   a potem buduje program.
3. Gotowy plik: `dist\VPBX-Manager.exe` (ok. 85 MB). Na inny komputer kopiujesz
   tylko ten plik; nie trzeba tam instalować Pythona.

Jeśli zbudowany program nie startuje, zbuduj go z oknem konsoli i uruchom
`dist\VPBX-Manager.exe` z PowerShell, żeby zobaczyć komunikat błędu:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1 -Console
```

Model głosu Wilga nie jest wbudowany w `.exe`. Pobiera się go raz w aplikacji
przyciskiem **„Pobierz model Wilga”** (Komunikaty głosowe → Wilga (lokalnie)).
Opis opcji budowania i rozwiązywanie problemów: [read-me-windows.md](read-me-windows.md).

## Konto i wybór zarządzanego numeru

1. Otwórz **Ustawienia konta** i wpisz login oraz hasło API.
2. Kliknij **Wybierz z katalogu**. Aplikacja pobierze wszystkie strony katalogu grupy.
3. Wyszukaj abonenta po numerze, nazwie, numerze wewnętrznym lub identyfikatorze.
   Wielkość liter, polskie znaki i formatowanie numeru nie muszą być identyczne.
4. Zaznacz wiersz i kliknij **Wybierz abonenta**. Możesz też użyć dwukliku lub Enter.
5. Kliknij **Zastosuj**, aby przełączyć aktywnego abonenta.
6. Jeśli chcesz zachować dane na kolejny start, kliknij **Zapisz dane** w ustawieniach.

Ręczne pole zarządzanego numeru zostało zastąpione katalogiem. Wybranie wiersza
przygotowuje zmianę; dopiero **Zastosuj** zmienia kontekst bieżącej pracy.
**Zapisz dane** zapisuje ustawienia na dysku i nie zastępuje przycisku Zastosuj.
Anulowanie okna katalogu nie zmienia wyboru. Aktywny abonent jest widoczny u góry.

Okno ustawień jest przypisane do okna głównego i zawsze pozostaje nad nim;
otwiera się na jego tle. Okno katalogu jest przypisane do okna ustawień: otwiera
się nad nim, a po wyborze abonenta lub anulowaniu fokus wraca do ustawień.
Komunikaty pojawiają się nad oknem, z którego zostały wywołane.

Zmiana konta lub abonenta czyści pobrane dane i niezapisane formularze oraz jest
niedostępna podczas operacji w tle. Po zmianie loginu lub hasła wybierz abonenta
ponownie z katalogu danego konta.

Aplikacja używa identyfikatora `userId` z katalogu, który może różnić się od numeru
telefonu. Katalog jest pobierany w kontekście aktualnego abonenta, a przy zmianie
konta lub braku aktywnego abonenta — podanego loginu. Widoczność pozycji w katalogu
nie potwierdza uprawnień administracyjnych do niej ani kompletności wszystkich
numerów dodatkowych. Błąd pobierania nie przełącza automatycznie abonenta.

### Przechowywanie hasła i kluczy

Hasło API i klucz ElevenLabs są przechowywane w portfelu systemowym, a nie
w plikach: Menedżer poświadczeń w Windows, GNOME Keyring lub KWallet w Linuksie,
Pęk kluczy w macOS (biblioteka `keyring`, wpis „VPBX Manager”). Plik
`settings.json` zawiera tylko login i zarządzany numer; leży w `~/.config/VPBX-Manager/` (Windows: `%APPDATA%\VPBX-Manager\`), wspólnym dla kodu i programu zbudowanego.

- Hasło zapisane dawniej w `settings.json` oraz klucz z `el-key.json` są przy
  pierwszym uruchomieniu przenoszone do portfela i usuwane z plików.
- **Zapisz dane** zapisuje hasło w portfelu; **Wyczyść** usuwa je stamtąd.
- Gdy portfel jest niedostępny (brak biblioteki `keyring`, brak usługi portfela,
  portfel zablokowany), okno ustawień pokazuje ostrzeżenie. Hasło i klucz nie są
  wtedy zapamiętywane ani zapisywane w pliku — trzeba je wpisać po uruchomieniu.
  Istniejące stare pliki z hasłem nie są w tej sytuacji kasowane.
- Portfel chroni przed odczytaniem hasła z pliku, kopii zapasowej lub repozytorium,
  ale nie przed programem działającym na tym samym koncie użytkownika.

## Dostępne moduły

| Moduł | Możliwości |
| --- | --- |
| Przekierowania | Standardowe, lista reguł selektywnych, dodawanie, edycja, aktywacja i usuwanie reguł; dzwonienie jednoczesne i sekwencyjne, selektywne akceptowanie i odrzucanie |
| Harmonogramy | Lista, oś czasu, tworzenie harmonogramów i wydarzeń, import CSV |
| Połączenia | Inicjowanie połączeń Click-to-Call |
| Call Center | Sprawdzenie dostępu, podgląd kolejek, stan ACD i udział agentów w przypisanych kolejkach |
| Usługi abonenta | Nie przeszkadzać, połączenie oczekujące, ukrywanie numeru, odrzucanie anonimowych, praca zdalna |
| Historia | Zakres dat, wyszukiwanie, filtry, lista, wykresy, eksport PDF/CSV/JSON |
| Komunikaty głosowe | ElevenLabs TTS lub lokalna Wilga, odsłuch i zapis nagrania do pliku MP3 |
| Profil użytkownika | Odczyt danych abonenta, kontaktu i strefy czasowej |
| Ustawienia konta | Dane API, wybór abonenta z katalogu i zapis ustawień |

## Przekierowania standardowe

W **Przekierowania → Standardowe** kliknij **Odśwież wszystkie** lub **Odśwież**
przy danym rodzaju. Dostępne są przekierowania:

- bezwarunkowe (`CallForwardingAlways`),
- przy zajętości (`CallForwardingBusy`),
- przy braku odpowiedzi (`CallForwardingNoAnswer`),
- przy niedostępności telefonu (`CallForwardingNotReachable`).

Każdy panel pokazuje stan, numer docelowy i czas odczytu. Zmień aktywność lub
numer i kliknij **Zapisz**. Sam przełącznik nie zapisuje zmian; wyłączenie usługi
zachowuje numer docelowy.

W panelu **Przy braku odpowiedzi** można także zmienić **Liczbę dzwonków przed
przekierowaniem**, niezależnie od numeru i aktywności. Formularz przyjmuje nieujemną
liczbę całkowitą; ograniczenia danej centrali sprawdza API. Sygnalizacja
`ringSplash` pozostaje bez zmian.

Przed zapisem aplikacja sprawdza, czy konfiguracja nie zmieniła się od odczytu,
a po zapisie pobiera rzeczywisty stan ponownie. Błąd blokuje zapis tylko danej
usługi do czasu odświeżenia. Inne rodzaje przekierowań pozostają niezależne.

## Reguły selektywne

W **Przekierowania → Reguły selektywne** odśwież listę. Możesz wyszukiwać reguły,
przeglądać szczegóły, edytować je i usuwać. Zaznaczenie kilku reguł obsługuje
Ctrl/Shift. Przyciski **Włącz** i **Wyłącz** zmieniają aktywność zaznaczonych reguł.

Nad listą znajduje się stan i przełącznik **Usługa selektywna**. Dotyczy on
wyłącznie `CallForwardingSelective` — przekierowań według reguł. Nie zmienia
przekierowań standardowych ani stanów pojedynczych reguł. Zmiana wymaga
potwierdzenia, a stan jest odczytywany ponownie po zapisie.

Aktywna reguła nie włącza automatycznie wyłączonej usługi selektywnej.
Po błędzie komunikacji stan pozostaje nieznany aż do odświeżenia.

### Dodawanie i edycja

Formularz **Dodaj regułę** pozwala wybrać harmonogramy, sposób przekierowania
i warunki numerów źródłowych. Harmonogramy użytkownika i grupy mają oznaczenia
`[U]` i `[G]`. Dostępne jest odświeżanie ich listy.

W **Edytuj regułę** pobierz listę, wybierz pozycję i kliknij **Wczytaj regułę**.
Możesz też przejść do edycji zaznaczonej pozycji bezpośrednio z listy reguł.
Numery źródłowe można wpisać po jednym w wierszu (maksymalnie 12 dla jednej
reguły) albo wczytać z CSV. Nazwa istniejącej reguły pozostaje bez zmian.

Dodatkowe warunki, których edytor nie pokazuje, są zachowywane. Ponowny odczyt
przed zapisem chroni przed nadpisaniem zmian wprowadzonych w centrali od czasu
wczytania formularza. Po zapisie lub jego błędzie należy ponownie wczytać regułę.
Przełącznik aktywności w edytorze działa osobno: po potwierdzeniu zapisuje stan,
bez zapisywania pozostałych zmian formularza.

## Call Center — pierwsza wersja

1. Wybierz abonenta w **Ustawieniach konta** i kliknij **Zastosuj**.
2. Otwórz **Call Center**, pozostaw domyślny zakres **Kolejki grupy** i kliknij
   **Sprawdź dostęp / kolejki**. Konto administratora odczytuje cały dostępny katalog
   grupy i rozpoznaje kolejki po profilach Call Center — także Standard i Premium,
   bez przełączania abonenta. Wynik kontroli znajdziesz w zakładce **Dostęp**.
   Zakres **Kolejki abonenta** ogranicza listę do jego relacji agenta/supervisora.
3. Wyszukaj i wybierz kolejkę. Ekran pokazuje typ, pojemność i konfigurację routingu
   oraz listę przypisanych agentów. Pojemność jest ustawieniem kolejki.
4. W **Agentach** zobaczysz nazwę, numer, stan ACD i udział w kolejce.
   W zakresie **Kolejki grupy** konto administratora odczytuje przypisania
   abonentów z katalogu grupy — także agentów kolejek Standard i Premium,
   do których zarządzany abonent nie jest przypisany. Lista obejmuje również
   przypisanych agentów, którzy obecnie nie dołączyli do kolejki.
5. Wybierz agenta i kliknij **Odczytaj / odśwież agenta**, następnie zmień stan
   i potwierdź zapis. Operacja dotyczy wybranej osoby i korzysta z bieżącego konta
   API; nie przełącza zarządzanego abonenta. **Odśwież listę agentów** pobiera
   ponownie przypisania i stany na żądanie.

Lista grupowa jest budowana na podstawie odczytu licencji Call Center i ustawień
poszczególnych abonentów, z maksymalnie trzema równoległymi żądaniami. Brak licencji
jest odróżniany od błędu dostępu. Jeśli części danych nie można odczytać, lista
jest oznaczona jako częściowa; niedostępny katalog nie jest prezentowany jako
potwierdzony brak agentów. Dostęp obejmuje wpisy udostępnione w katalogu grupy.

W zakresie **Kolejki abonenta** pozostaje lista według jego relacji agenta lub
supervisora. Pełna lista odświeża się po wyborze kolejki i na żądanie.
Nie ma automatycznego odpytywania ani monitoringu połączeń.
Ręczne odświeżenie listy wymaga ponownego odczytu wybranego agenta przed zapisem.

**Zmień stan ACD** zapisuje stan agenta we wszystkich jego kolejkach, po
potwierdzeniu. Dostępne stany: zalogowany, dostępny, niedostępny, praca po rozmowie,
wylogowany. Przy niedostępności wybierz aktywny kod, jeśli wymaga go centrala.
Jeśli zasad kodów nie uda się odczytać, przejście na Niedostępny jest zablokowane.
Wylogowanie korzysta z kontroli centrali chroniącej ostatniego obsługującego agenta.

**Dołącz do kolejki / Opuść kolejkę** zmienia udział tylko w aktualnie wybranej,
już przypisanej kolejce. Nie przypisuje nowych agentów. Opuszczenie jest dostępne,
gdy pozwala na to odczytane ustawienie centrali. Obie operacje sprawdzają konflikt
przed zapisem i odczytują stan po zapisie. Zmiana stanu jest blokowana, gdy agent
nie jest już przypisany do wybranej kolejki; błąd wymaga ponownego odczytu agenta.

Rozpoznawanie kolejek grupy odbywa się na żądanie, z maksymalnie trzema
równoległymi odczytami profili.
Zakładka Dostęp pokazuje nieodczytane profile. Zwykły abonent może zwrócić błąd
profilu Call Center; taki wynik nie jest podstawą do dodania go jako kolejki.
Ukryte wpisy katalogu lub niedostępne profile ograniczają kompletność listy.
Lista grupowa nie nadaje abonentowi relacji agenta ani supervisora.

Wybór kolejki nie zmienia globalnie zarządzanego numeru. Monitoring oczekujących
połączeń został usunięty na życzenie użytkownika: aplikacja nie odpytuje `/calls`,
nie ma timera ani kanału subskrypcji zdarzeń Call Center. Obsługa stanów ACD
agentów pozostaje dostępna. Transfery, priorytety i polityki Premium nie są wdrożone.

Odczyty na koncie administratora potwierdziły Standard i Premium oraz odpowiednio
1 i 2 przypisanych agentów.
Dawny błąd HTTP 500 odczytu połączeń jest informacją historyczną, a nie bieżącym
ograniczeniem modułu, ponieważ to żądanie zostało usunięte.

### Kolejki agenta

Po kliknięciu **Odczytaj / odśwież agenta** tabela **Kolejki agenta** pokazuje
wszystkie kolejki przypisane wybranej osobie — także te, które opuściła — wraz
z udziałem i zgodą centrali na opuszczenie. Zaznacz wiersz i użyj przycisku
**Dołącz do zaznaczonej kolejki / Opuść zaznaczoną kolejkę**. Nie trzeba zmieniać
kolejki wybranej u góry. Operacja ma te same zabezpieczenia co przycisk przy
wybranej kolejce: potwierdzenie, kontrolę konfliktu i odczyt po zapisie.
Zakres **Kolejki abonenta** pokazuje również kolejki opuszczone przez abonenta,
z dopiskiem „poza kolejką”.

### Statystyki Call Center — w przygotowaniu

Docelowo mają to być raporty kolejki i konsultantów za okres, takie jak w panelu
operatora, pobierane z centrali bez kanału zdarzeń. Nie są jeszcze podłączone.
Znaleziono operację raportową `GroupCallCenterGetInstanceStatisticsRequest`, ale
adres i sposób dostępu do raportów w tej instalacji wymagają ustalenia.
Nie zastępujemy tych statystyk chwilowymi stanami agentów ani historią abonenta.

## Usługi abonenta

W **Usługi abonenta** kliknij **Odśwież wszystkie** lub **Odśwież** przy usłudze.
Dostępne są: Nie przeszkadzać (`DoNotDisturb`), połączenie oczekujące
(`CallWaiting`), ukrywanie numeru (`CallingLineIDDeliveryBlocking`), odrzucanie
połączeń anonimowych (`AnonymousCallRejection`) i praca zdalna (`RemoteOffice`,
z numerem zdalnym). Zmień przełącznik i kliknij **Zapisz zmiany**; zapis wymaga
potwierdzenia, sprawdza konflikt i odczytuje stan ponownie. Przy „Nie przeszkadzać”
można włączyć dzwonek przypominający przy zablokowanym połączeniu (`ringSplash`).

## Funkcje zależne od pakietu abonenta

Dostępne funkcje zależą od pakietu abonenta (np. minimum, standard, premium).
Aplikacja nie zakłada zawartości pakietów: przy otwarciu ekranów **Standardowe**,
**Dzwonienie i filtrowanie** i **Usługi abonenta** oraz przy **Odśwież wszystkie**
odczytuje listę usług przypisanych abonentowi (`GET /user/<id>/services`) i pokazuje
tylko karty tych usług. Nad kartami widać, których funkcji brakuje w pakiecie.
Lista reguł selektywnych informuje, gdy przekierowania selektywne nie są przypisane.
Jeśli listy usług nie da się odczytać, widoczne są wszystkie funkcje, a ekran
pokazuje ostrzeżenie. Lista jest pamiętana przez 5 minut dla danego konta i numeru.

### Dzwonienie i filtrowanie

Zakładka w **Przekierowaniach**, dla usług z pakietu (zwykle premium):

- **Dzwonienie jednoczesne** (`SimultaneousRingPersonal`): włączenie, do 10
  dodatkowych numerów, zachowanie podczas rozmowy, potwierdzenie odebrania.
- **Dzwonienie sekwencyjne** (`SequentialRing`): do 5 kolejnych numerów z liczbą
  dzwonków, ustawienia numeru abonenta. Usługa działa według aktywnych kryteriów.
- **Selektywne akceptowanie** i **selektywne odrzucanie połączeń**
  (`SelectiveCallAcceptance`, `SelectiveCallRejection`).

Kryteria (godziny, numery dzwoniących) można tu tylko włączać i wyłączać; tworzy
się je w portalu operatora. Zapis wymaga potwierdzenia, sprawdza konflikt i
odczytuje stan ponownie; wysyłane są tylko zmienione kryteria.

## Harmonogramy i import CSV

Moduł umożliwia przeglądanie harmonogramów godzinowych i dni wolnych na poziomie
użytkownika i grupy. Tworzenie obejmuje harmonogram, a następnie jego wydarzenia,
z obsługą dat, godzin, całego dnia i powtarzalności.

Import harmonogramów używa pliku ze średnikiem jako separatorem, datami
DD/MM/RRRR i godzinami GG:MM. Wzór: [`przyklad-import.csv`](przyklad-import.csv)
(numery w nim są fikcyjne). Aplikacja sprawdza wiersze przed wysłaniem i pokazuje
podgląd. Wydarzenia nocne należy przygotować w formularzu z datą końca następnego
dnia; format CSV opisuje wydarzenia w obrębie jednego dnia.

Błąd dodania wydarzenia zatrzymuje tworzenie powiązanych reguł przekierowania.
Wcześniej zapisane wydarzenia pozostają w centrali. Przed ponowieniem sprawdź
harmonogram i usuń z CSV już zapisane pozycje. Timeout nie przesądza, czy zapis
się wykonał; aplikacja nie ponawia go automatycznie. Po imporcie ponownie wczytaj plik.

## Historia, wykresy i eksport

W **Historii** wybierz zakres dat i kliknij **Pobierz**. Filtr rodzaju połączenia
oraz wyszukiwanie numeru lub nazwy dotyczą listy i wykresów. Tabela pokazuje
100 rekordów na stronę. Widok **Wykresy** zawiera podsumowanie, liczbę połączeń
w czasie oraz porównanie typów połączeń.

| Widok / eksport | Uwzględniane dane |
| --- | --- |
| Lista | Pasujące rekordy, podzielone na strony |
| Wykresy | Wszystkie pasujące pobrane rekordy, niezależnie od strony tabeli |
| PDF | Pobrany zakres dat i aktualne filtry, w tym tekst wyszukiwania |
| CSV / JSON | Cały pobrany zakres, niezależnie od filtrów |

### Eksport PDF

Po pobraniu historii ustaw filtry i kliknij **Eksportuj PDF** w widoku listy
lub wykresów. Eksport uwzględnia również frazę wpisaną przed naciśnięciem Enter.
Po zmianie dat trzeba ponownie pobrać historię przed eksportem.

Raport zawiera zarządzany numer, pobrany zakres, filtry, czas utworzenia,
podsumowanie, oba wykresy i tabelę wartości przedziałów czasu. Zapis działa w tle,
bez dodatkowych zapytań do centrali. PDF korzysta z ReportLab i osadzonej czcionki
FreeSans; licencja znajduje się w [assets/fonts/LICENSE.txt](assets/fonts/LICENSE.txt).

### Odczytywanie wykresów

Daty prezentowane są w strefie Europe/Warsaw. Podstawą osi czasu jest początek
połączenia, zastępczo odpowiedź lub zakończenie. Rekordy bez poprawnej daty są
liczone w podsumowaniu, ale pomijane na osi czasu i wykazane osobno.
API może ograniczać historię: wykres nie gwarantuje kompletności danych operatora,
a pusty przedział oznacza zero w pobranych danych.

Oś słupków zaczyna się od zera. Etykiety podają wartości i udziały, dzięki czemu
odczyt nie zależy tylko od kolorów. Dłuższe zakresy mają najwyżej 40 równych
przedziałów dni (ostatni może być krótszy). Szczegóły są dostępne po najechaniu
myszką lub strzałkami po wybraniu wykresu. Wykresy wykorzystują Tk Canvas.

Podstawy projektu: [ONS — osie i siatki](https://service-manual.ons.gov.uk/data-visualisation/guidance/axes-and-gridlines)
oraz [ONS — kolory](https://service-manual.ons.gov.uk/data-visualisation/colours/using-colours-in-charts).

## Komunikaty głosowe i IVR

Moduł komunikatów pozwala wpisać tekst, wybrać głos i model ElevenLabs,
wygenerować nagranie oraz odsłuchać je, zatrzymać i zapisać jako MP3.
Generowanie wymaga klucza API ElevenLabs. Zamiast ElevenLabs można wybrać
lokalny silnik **Wilga** (przełącznik w prawym górnym rogu zakładki): działa
offline, bez klucza, ma 7 polskich głosów i regulację tempa. Pakiety `wilga`
i `lameenc` instalują się przy starcie aplikacji (uruchomionej z kodu). Model
(~24 MB) pobiera się raz przyciskiem **„Pobierz model Wilga”** do folderu
ustawień (Windows: `%APPDATA%\VPBX-Manager\wilga\pl\`). Licencja modelu (CC BY-NC 4.0) dopuszcza tylko użytek niekomercyjny.
Odsłuch na Windows używa wbudowanego odtwarzania systemu (bez FFmpeg); na
Linuksie korzysta z dostępnego odtwarzacza: `ffplay`, `mpg123`, `cvlc` lub `mplayer`.

Przycisk **Zapisz jako MP3…** otwiera okno wyboru miejsca i nazwy pliku.
Moduł nie pobiera nagrań z centrali ani ich do niej nie wysyła: dokumentacja XSI
nie zawiera polecenia pobrania treści nagrania, a odczyt konfiguracji zapowiedzi
został usunięty 2026-11-14. Nagranie wgrywa się do centrali poza aplikacją.
Moduł nie jest też edytorem drzewa IVR.
W używanej dokumentacji XSI nie potwierdzono API konfiguracji menu Auto Attendant.

## Rozwiązywanie problemów

- **Brak katalogu:** sprawdź login, hasło i komunikat pod tabelą, następnie użyj
  **Odśwież katalog**. Dostęp zależy od konta i abonenta, w którego kontekście
  pobierany jest katalog.
- **Brak wyników:** wyczyść frazę wyszukiwania. Pusty katalog i brak dopasowania
  mają osobne komunikaty.
- **Całkowicie puste okno katalogu:** zamknij aplikację i uruchom aktualny kod
  ponownie. Wprowadzono poprawkę otwierania okna; jeśli problem wróci, zachowaj
  komunikat błędu z terminala i zrzut okna.
- **Nie można zmienić abonenta lub zamknąć aplikacji:** poczekaj na zakończenie
  operacji w tle; odtwarzanie nagrania można zatrzymać przyciskiem Stop.
- **Stan usługi nieznany lub konflikt zapisu:** odśwież dane i ponownie sprawdź
  konfigurację przed zapisem.
