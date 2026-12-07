# Certyfikaty systemowe (także firmowe firewalle) – przed importem requests.
from core import ssl_setup
ssl_setup.install()

# All calls go through one keep-alive session; same call signatures as requests.
from core import http as requests
import base64
import xml.etree.ElementTree as ET
from core.config import API_BASE_URL
from core.validation import validate_event

class VPBXClient:
    """Klient ułatwiający komunikację z REST API centrali VPBX."""

    def __init__(self):
        self.base_url = API_BASE_URL
        self.headers = {
            "Content-Type": "application/json"
        }

    def _get_auth_header(self, username, password):
        """Pomocnicza funkcja generująca ręcznie token Basic Auth"""
        # Zgodnie z wytycznymi z polecenia cURL:
        # Wklejamy pole hasła dokładnie w miejsce: 'Authorization: Basic tutaj ma być hasło'
        # Ignorujemy wbudowane enkodowanie base64(user:pass)
        return f"Basic {password}"

    def get_schedules(self, username, password, target_user, schedule_level=None):
        """Pobiera harmonogramy dla użytkownika.
        schedule_level=None → jedno zapytanie bez parametru, zwraca User+Group (zalecane).
        schedule_level='User'/'Group' → filtrowane (do użytku zaawansowanego).
        """
        import base64
        import json

        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"
        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        endpoint = f"{self.base_url}/user/{target_user}/profile/Schedule"
        # Brak parametru scheduleLevel → API zwraca wszystkie harmonogramy (User + Group)
        params = {"scheduleLevel": schedule_level} if schedule_level else {}

        credentials = f"{username}:{password}"
        encoded_credentials = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')

        headers = {
            "Accept": "application/json",
            "Authorization": f"Basic {encoded_credentials}",
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        try:
            response = requests.get(endpoint, headers=headers, params=params, timeout=15)
            if response.status_code != 200:
                raise Exception(f"Kod błędu: {response.status_code}\nOdpowiedź:\n{response.text}")
            return json.dumps(response.json(), indent=4, ensure_ascii=False)
        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")
        except ValueError:
            raise Exception(f"Błąd formatowania odpowiedzi: {response.text}")

    def get_schedule_details(self, username, password, target_user, schedule_type, schedule_name):
        """Pobiera szczegóły danego harmonogramu (wydarzenia)"""
        import base64
        import json
        import urllib.parse

        # Automatyczne dodawanie domeny
        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"

        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        sched_type_path = "Time" if schedule_type == "Time" else "Holiday"
        encoded_name = urllib.parse.quote(schedule_name)

        endpoint = f"{self.base_url}/user/{target_user}/profile/Schedule/{sched_type_path}/{encoded_name}"

        credentials = f"{username}:{password}"
        encoded_credentials = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')
        auth_val = f"Basic {encoded_credentials}"

        headers = {
            "Accept": "application/json",
            "Authorization": auth_val,
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        try:
            response = requests.get(
                endpoint,
                headers=headers,
                timeout=15
            )

            if response.status_code != 200:
                raise Exception(f"Kod błędu: {response.status_code}\nOdpowiedź:\n{response.text}")

            return json.dumps(response.json(), indent=4, ensure_ascii=False)

        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")
        except ValueError:
            raise Exception(f"Błąd formatowania odpowiedzi: {response.text}")

    def add_selective_forward_criteria(self, username, password, target_user, criteria_name, time_schedule, holiday_schedule, fwd_selection, fwd_number, from_selection, anon_callers, unavail_callers, phone_numbers, time_schedule_level="User", holiday_schedule_level="User"):
        import base64
        import xml.sax.saxutils as saxutils

        # Automatyczne dodawanie domeny
        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"

        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        endpoint = f"{self.base_url}/user/{target_user}/services/CallForwardingSelective/criteria"

        credentials = f"{username}:{password}"
        encoded_credentials = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')
        auth_val = f"Basic {encoded_credentials}"

        headers = {
            "Content-Type": "application/xml",
            "Authorization": auth_val,
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        if fwd_selection == "Do Not Forward":
            fwd_selection = "Do not forward"

        xml_lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<CallForwardingSelectiveCriteria xmlns="http://schema.broadsoft.com/xsi">',
            f'  <forwardToNumberSelection>{fwd_selection}</forwardToNumberSelection>'
        ]

        if fwd_selection == "Forward To Specified Number" and fwd_number:
            xml_lines.append(f'  <forwardToPhoneNumber>{saxutils.escape(fwd_number)}</forwardToPhoneNumber>')

        xml_lines.append('  <criteria>')
        xml_lines.append(f'    <criteriaName>{saxutils.escape(criteria_name)}</criteriaName>')

        if time_schedule and time_schedule not in ("Brak", "Brak harmonogramów User", "Brak pobranych harmonogramów"):
            xml_lines.append('    <timeSchedule>')
            xml_lines.append(f'      <level>{time_schedule_level}</level>')
            xml_lines.append(f'      <name>{saxutils.escape(time_schedule)}</name>')
            xml_lines.append('    </timeSchedule>')

        if holiday_schedule and holiday_schedule not in ("Brak", "Brak harmonogramów User", "Brak pobranych harmonogramów"):
            xml_lines.append('    <holidaySchedule>')
            xml_lines.append(f'      <level>{holiday_schedule_level}</level>')
            xml_lines.append(f'      <name>{saxutils.escape(holiday_schedule)}</name>')
            xml_lines.append('    </holidaySchedule>')

        xml_lines.append('    <criteriaFromDn>')
        xml_lines.append(f'      <fromDnCriteriaSelection>{from_selection}</fromDnCriteriaSelection>')
        xml_lines.append(f'      <includeAnonymousCallers>{"true" if anon_callers else "false"}</includeAnonymousCallers>')
        xml_lines.append(f'      <includeUnavailableCallers>{"true" if unavail_callers else "false"}</includeUnavailableCallers>')

        if from_selection == "Specified Only" and phone_numbers:
            xml_lines.append('      <phoneNumberList>')
            for number in phone_numbers:
                xml_lines.append(f'        <phoneNumber>{saxutils.escape(number)}</phoneNumber>')
            xml_lines.append('      </phoneNumberList>')

        xml_lines.append('    </criteriaFromDn>')
        xml_lines.append('  </criteria>')
        xml_lines.append('</CallForwardingSelectiveCriteria>')

        xml_body = "\n".join(xml_lines)

        try:
            response = requests.post(
                endpoint,
                headers=headers,
                data=xml_body.encode('utf-8'),
                timeout=15
            )

            if response.status_code not in (200, 201):
                raise Exception(f"Kod błędu: {response.status_code}\nOdpowiedź:\n{response.text}")

            return True
        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")


    def get_selective_forward_criteria(self, username, password, target_user):
        """Pobiera listę wszystkich kryteriów CallForwardingSelective dla użytkownika"""
        import base64, json

        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"
        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        # Endpoint bez /criteria – zwraca całą usługę razem z listą kryteriów
        endpoint = f"{self.base_url}/user/{target_user}/services/CallForwardingSelective"

        credentials = f"{username}:{password}"
        encoded = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')

        headers = {
            "Accept": "application/json",
            "Authorization": f"Basic {encoded}",
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        try:
            response = requests.get(endpoint, headers=headers, timeout=15)
            if response.status_code != 200:
                raise Exception(f"Kod błędu: {response.status_code}\nOdpowiedź:\n{response.text}")
            return json.dumps(response.json(), indent=4, ensure_ascii=False)
        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")
        except ValueError:
            raise Exception(f"Błąd formatowania odpowiedzi: {response.text}")

    def get_single_criterion(self, username, password, target_user, criteria_name):
        """Pobiera szczegóły jednego kryterium CallForwardingSelective"""
        import base64, json, urllib.parse

        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"
        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        encoded_name = urllib.parse.quote(criteria_name, safe='')
        endpoint = f"{self.base_url}/user/{target_user}/services/CallForwardingSelective/criteria/{encoded_name}"

        credentials = f"{username}:{password}"
        encoded = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')

        headers = {
            "Accept": "application/json",
            "Authorization": f"Basic {encoded}",
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        try:
            response = requests.get(endpoint, headers=headers, timeout=15)
            if response.status_code != 200:
                raise Exception(f"Kod błędu: {response.status_code}\nOdpowiedź:\n{response.text}")
            return response.json()
        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")
        except ValueError:
            raise Exception(f"Błąd formatowania odpowiedzi: {response.text}")

    def get_group_directory(self, username, password, anchor_user):
        from urllib.parse import quote
        from core.directory import parse_directory_page
        username = username if "@" in username else f"{username}@vpbx.plus.pl"
        anchor_user = anchor_user if "@" in anchor_user else f"{anchor_user}@vpbx.plus.pl"
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        endpoint = f"{self.base_url}/user/{quote(anchor_user, safe='@')}/directories/Group"
        start, page_size, expected_total = 1, 100, None
        users = {}
        seen_pages = set()
        for _ in range(1000):
            response = requests.get(endpoint, headers={"Authorization": f"Basic {token}", "Accept": "application/xml"},
                                    params={"start": start, "results": page_size}, timeout=15)
            if response.status_code != 200:
                raise ValueError(f"Nie pobrano katalogu grupy: HTTP {response.status_code}. Sprawdź konto i uprawnienia do katalogu.")
            entries, count, returned_start, total = parse_directory_page(response.text)
            if returned_start is not None and returned_start != start:
                raise ValueError("Centrala zwróciła inną stronę katalogu. Odśwież listę.")
            if expected_total is not None and total != expected_total:
                raise ValueError("Katalog zmienił się podczas pobierania. Odśwież listę.")
            expected_total = total
            fingerprint = response.text
            if count and fingerprint in seen_pages:
                raise ValueError("Centrala powtarza stronę katalogu; lista nie jest kompletna.")
            seen_pages.add(fingerprint)
            for entry in entries: users[entry['user_id']] = entry
            if total is not None and start + count > total:
                return sorted(users.values(), key=lambda item: (item['name'].casefold(), item['number'], item['user_id']))
            if count == 0:
                if total is not None and start <= total:
                    raise ValueError("Nie pobrano wszystkich wpisów katalogu. Odśwież listę.")
                return sorted(users.values(), key=lambda item: (item['name'].casefold(), item['number'], item['user_id']))
            start += count
        raise ValueError("Katalog przekracza limit stron; lista nie została udostępniona jako kompletna.")

    def get_basic_forwarding(self, username, password, target_user, service):
        from core.basic_forwarding import read_forwarding
        xml = self._basic_forwarding_request("GET", username, password, target_user, service)
        read_forwarding(service, xml)
        return xml

    def update_basic_forwarding(self, username, password, target_user, service, original_xml, active, number, rings=None):
        from core.basic_forwarding import forwarding_xml
        body = forwarding_xml(service, original_xml, active, number, rings)
        current = self.get_basic_forwarding(username, password, target_user, service)
        if ET.canonicalize(current, strip_text=True) != ET.canonicalize(original_xml, strip_text=True):
            raise ValueError("Ustawienia zmieniły się w centrali. Odśwież panel przed zapisem.")
        self._basic_forwarding_request("PUT", username, password, target_user, service, body)
        # The caller displays the actual state returned by this read, not a guessed success.
        return self.get_basic_forwarding(username, password, target_user, service)

    def get_user_service(self, username, password, target_user, service):
        from core.user_services import read_service
        xml = self._user_service_request("GET", username, password, target_user, service)
        read_service(service, xml)
        return xml

    def update_user_service(self, username, password, target_user, service, original_xml, active, number='', options=None):
        from core.user_services import service_xml
        body = service_xml(service, original_xml, active, number, options)
        current = self.get_user_service(username, password, target_user, service)
        if ET.canonicalize(current, strip_text=True) != ET.canonicalize(original_xml, strip_text=True):
            raise ValueError("Ustawienia zmieniły się w centrali. Odśwież panel przed zapisem.")
        self._user_service_request("PUT", username, password, target_user, service, body)
        # The caller displays the actual state returned by this read, not a guessed success.
        return self.get_user_service(username, password, target_user, service)

    def get_assigned_services(self, username, password, target_user, refresh=False):
        """Services assigned to the subscriber (decided by the package).

        Cached for a few minutes per account and subscriber, so every screen
        can check availability without repeating the request.
        """
        import threading, time
        from urllib.parse import quote
        from core.assigned import parse
        if not hasattr(self, '_assigned_cache'):
            self._assigned_cache, self._assigned_lock = {}, threading.Lock()
        key = (username, password, target_user)
        with self._assigned_lock:
            cached = self._assigned_cache.get(key)
        if cached and not refresh and time.monotonic() - cached[0] < 300:
            return cached[1]
        login = username if "@" in username else f"{username}@vpbx.plus.pl"
        target = target_user if "@" in target_user else f"{target_user}@vpbx.plus.pl"
        token = base64.b64encode(f"{login}:{password}".encode()).decode()
        response = requests.get(f"{self.base_url}/user/{quote(target, safe='@')}/services",
                                headers={"Authorization": f"Basic {token}", "Accept": "application/xml"}, timeout=15)
        if response.status_code != 200:
            raise ValueError(f"Lista usług abonenta: HTTP {response.status_code}")
        assigned = parse(response.text)
        with self._assigned_lock:
            self._assigned_cache[key] = (time.monotonic(), assigned)
        return assigned

    def get_premium_service(self, username, password, target_user, service):
        from core.premium import SERVICES, read
        if service not in SERVICES:
            raise ValueError("Nieobsługiwana usługa.")
        xml = self._service_request("GET", username, password, target_user, service)
        read(service, xml)
        return xml

    def update_premium_service(self, username, password, target_user, service, original_xml, values):
        from core.premium import build
        body = build(service, original_xml, values)
        current = self.get_premium_service(username, password, target_user, service)
        if ET.canonicalize(current, strip_text=True) != ET.canonicalize(original_xml, strip_text=True):
            raise ValueError("Ustawienia zmieniły się w centrali. Odśwież panel przed zapisem.")
        self._service_request("PUT", username, password, target_user, service, body)
        # The caller displays the actual state returned by this read, not a guessed success.
        return self.get_premium_service(username, password, target_user, service)

    def _user_service_request(self, method, username, password, target_user, service, body=None):
        from core.user_services import SERVICES
        if service not in SERVICES:
            raise ValueError("Nieobsługiwana usługa abonenta.")
        return self._service_request(method, username, password, target_user, service, body)

    def _basic_forwarding_request(self, method, username, password, target_user, service, body=None):
        from core.basic_forwarding import SERVICES
        if service not in SERVICES:
            raise ValueError("Nieobsługiwany rodzaj przekierowania.")
        return self._service_request(method, username, password, target_user, service, body)

    def _service_request(self, method, username, password, target_user, service, body=None):
        from urllib.parse import quote
        username = username if "@" in username else f"{username}@vpbx.plus.pl"
        target_user = target_user if "@" in target_user else f"{target_user}@vpbx.plus.pl"
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        response = requests.request(method,
            f"{self.base_url}/user/{quote(target_user, safe='@')}/services/{service}",
            headers={"Authorization": f"Basic {token}", "Accept": "application/xml", "Content-Type": "application/xml"},
            data=body, timeout=15)
        if response.status_code not in ((200,) if method == "GET" else (200, 204)):
            raise ValueError(f"{service}: HTTP {response.status_code}\n{response.text}")
        return response.text

    def set_forwarding_service_active(self, username, password, target_user, active):
        from core.forwarding import tag
        if type(active) is not bool:
            raise ValueError("Niepoprawny stan usługi.")
        root = ET.Element(tag("CallForwardingSelective"))
        ET.SubElement(root, tag("active")).text = str(active).lower()
        username = username if "@" in username else f"{username}@vpbx.plus.pl"
        target_user = target_user if "@" in target_user else f"{target_user}@vpbx.plus.pl"
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        response = requests.put(
            f"{self.base_url}/user/{target_user}/services/CallForwardingSelective",
            headers={"Authorization": f"Basic {token}", "Content-Type": "application/xml"},
            data=ET.tostring(root, encoding="utf-8", xml_declaration=True), timeout=15)
        if response.status_code not in (200, 204):
            raise ValueError(f"Zmiana stanu usługi nie powiodła się: HTTP {response.status_code}\n{response.text}")

    def set_criteria_active(self, username, password, target_user, names, active):
        from core.forwarding import activation_xml
        body = activation_xml(names, active)
        username = username if "@" in username else f"{username}@vpbx.plus.pl"
        target_user = target_user if "@" in target_user else f"{target_user}@vpbx.plus.pl"
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        response = requests.put(
            f"{self.base_url}/user/{target_user}/services/CallForwardingSelective",
            headers={"Authorization": f"Basic {token}", "Content-Type": "application/xml"},
            data=body, timeout=15)
        if response.status_code not in (200, 204):
            raise ValueError(f"Zmiana stanu nie powiodła się: HTTP {response.status_code}\n{response.text}")

    def get_criterion_xml(self, username, password, target_user, criteria_name):
        return self._criterion_xml_request("GET", username, password, target_user, criteria_name)

    def update_selective_forward_criterion(self, username, password, target_user, criteria_name, original_xml, values):
        from core.forwarding import update_criterion_xml
        body = update_criterion_xml(original_xml, values)
        return self._criterion_xml_request("PUT", username, password, target_user, criteria_name, body)

    def _criterion_xml_request(self, method, username, password, target_user, criteria_name, body=None):
        from urllib.parse import quote
        username = username if "@" in username else f"{username}@vpbx.plus.pl"
        target_user = target_user if "@" in target_user else f"{target_user}@vpbx.plus.pl"
        url = f"{self.base_url}/user/{target_user}/services/CallForwardingSelective/criteria/{quote(criteria_name, safe='')}"
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        response = requests.request(method, url, headers={"Authorization": f"Basic {token}",
            "Accept": "application/xml", "Content-Type": "application/xml"}, data=body, timeout=15)
        expected = (200,) if method == "GET" else (200, 204)
        if response.status_code not in expected:
            raise ValueError(f"Błąd API: HTTP {response.status_code}\n{response.text}")
        return response.text

    def delete_selective_forward_criterion(self, username, password, target_user, criteria_name):
        """Usuwa jedno kryterium CallForwardingSelective"""
        import base64, urllib.parse

        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"
        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        encoded_name = urllib.parse.quote(criteria_name, safe='')
        endpoint = f"{self.base_url}/user/{target_user}/services/CallForwardingSelective/criteria/{encoded_name}"

        credentials = f"{username}:{password}"
        encoded = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')

        headers = {
            "Authorization": f"Basic {encoded}",
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        try:
            response = requests.delete(endpoint, headers=headers, timeout=15)
            if response.status_code not in (200, 204):
                raise Exception(f"Kod błędu: {response.status_code}\nOdpowiedź:\n{response.text}")
            return True
        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")


    def make_call(self, username: str, password: str, caller_user: str, address: str) -> dict:
        """
        Inicjuje połączenie wychodzące przez XSI Actions.
        POST /user/{caller_user}/calls/new?address={address}
        Zwraca dict: {"ok": bool, "status": int, "text": str}
        """
        import base64, urllib.parse

        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"
        if "@" not in caller_user:
            caller_user = f"{caller_user}@vpbx.plus.pl"

        endpoint = f"{self.base_url}/user/{caller_user}/calls/new"
        params   = {"address": address}
        enc      = base64.b64encode(f"{username}:{password}".encode()).decode()
        headers  = {
            "Accept":        "application/json",
            "Authorization": f"Basic {enc}",
            "User-Agent":    "PostmanRuntime/7.32.3",
        }

        try:
            resp = requests.post(endpoint, headers=headers, params=params, timeout=15)
            return {
                "ok":     resp.status_code in (200, 201),
                "status": resp.status_code,
                "text":   resp.text,
            }
        except requests.exceptions.RequestException as e:
            return {"ok": False, "status": 0, "text": str(e)}


    def get_call_history_raw(self, username, password, target_user, date_from, date_to):
        """Pobiera historię połączeń użytkownika i zwraca ją jako niesparsowany tekst JSON"""
        import base64
        import json

        # Automatyczne dodawanie domeny
        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"

        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        endpoint = f"{self.base_url}/user/{target_user}/directories/EnhancedCallLogs"

        # Parametry URL
        params = {
            "startTime": f"{date_from}T00:00:00Z",
            "endTime": f"{date_to}T23:59:59Z"
        }

        credentials = f"{username}:{password}"
        encoded_credentials = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')
        auth_val = f"Basic {encoded_credentials}"

        headers = {
            "Accept": "application/json",
            "Authorization": auth_val,
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        try:
            response = requests.get(
                endpoint,
                headers=headers,
                params=params,
                timeout=15
            )

            if response.status_code != 200:
                raise Exception(f"Kod błędu: {response.status_code}\nOdpowiedź:\n{response.text}")

            return json.dumps(response.json(), indent=4, ensure_ascii=False)

        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")
        except ValueError:
            raise Exception(f"Serwer nie zwrócił JSONa: {response.text}")

    def get_user_profile(self, username, password, target_user):
        """Pobiera profil użytkownika w formacie JSON (z automatyczną korektą domeny)"""
        import base64
        import json

        # Automatyczne dodawanie domeny dla konta logowania
        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"

        # Automatyczne dodawanie domeny dla sprawdzanego numeru
        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        endpoint = f"{self.base_url}/user/{target_user}/profile"

        credentials = f"{username}:{password}"
        encoded_credentials = base64.b64encode(credentials.encode('utf-8')).decode('utf-8')
        auth_val = f"Basic {encoded_credentials}"

        headers = {
            "Accept": "application/json",
            "Authorization": auth_val,
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        try:
            response = requests.get(
                endpoint,
                headers=headers,
                timeout=15
            )

            if response.status_code != 200:
                # Jeśli błąd, wyświetlamy jako JSON, ale rzucamy wyjątek by UI wyłapało
                error_msg = f"Kod błędu: {response.status_code}\nOdpowiedź serwera:\n{response.text}"
                raise Exception(error_msg)

            return json.dumps(response.json(), indent=4, ensure_ascii=False)

        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")
        except ValueError:
            raise Exception(f"Błąd formatowania odpowiedzi: {response.text}")

    def create_schedule_only(self, username, password, target_user, sched_type, sched_name):
        """Tworzy pusty harmonogram. Nazwa i typ idą w XML body, nie w URL."""
        import base64, xml.sax.saxutils as sx
        if "@" not in username: username = f"{username}@vpbx.plus.pl"
        if "@" not in target_user: target_user = f"{target_user}@vpbx.plus.pl"
        sched_path = "Time" if sched_type == "Time" else "Holiday"
        endpoint = f"{self.base_url}/user/{target_user}/profile/Schedule/{sched_path}"
        enc = base64.b64encode(f"{username}:{password}".encode()).decode()
        headers = {
            "Content-Type": "application/xml",
            "Accept": "application/json",
            "Authorization": f"Basic {enc}",
            "User-Agent": "PostmanRuntime/7.32.3"
        }
        xml_body = (
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<Schedule xmlns="http://schema.broadsoft.com/xsi">\n'
            f'    <scheduleDetail type="{sched_path}">\n'
            f'        <name>{sx.escape(sched_name)}</name>\n'
            f'        <level>User</level>\n'
            f'    </scheduleDetail>\n'
            f'</Schedule>'
        )
        resp = requests.post(endpoint, headers=headers, data=xml_body.encode("utf-8"), timeout=15)
        if resp.status_code not in (200, 201):
            raise Exception(f"Kod błędu: {resp.status_code}\n{resp.text}")
        return True


    def add_event_to_schedule(self, username, password, target_user, sched_name, sched_type, event_data):
        """Dodaje zdarzenie do harmonogramu z obsługą wzorów powtarzania."""
        validate_event(event_data)
        import base64, urllib.parse, xml.sax.saxutils as sx
        if "@" not in username: username = f"{username}@vpbx.plus.pl"
        if "@" not in target_user: target_user = f"{target_user}@vpbx.plus.pl"
        sched_path = "time" if sched_type == "Time" else "holiday"
        endpoint = f"{self.base_url}/user/{target_user}/profile/schedule/{sched_path}/{urllib.parse.quote(sched_name)}/event"
        enc = base64.b64encode(f"{username}:{password}".encode()).decode()
        headers = {"Content-Type": "application/xml", "Authorization": f"Basic {enc}", "User-Agent": "PostmanRuntime/7.32.3"}

        name   = sx.escape(event_data.get("name", "Event"))
        sd     = sx.escape(event_data.get("start_date", ""))
        ed     = sx.escape(event_data.get("end_date", sd))
        allday = event_data.get("allday", False)
        if allday:
            st_xml = "<startTime><hour>0</hour><minute>0</minute></startTime>"
            et_xml = "<endTime><hour>23</hour><minute>59</minute></endTime>"
        else:
            sh, sm = (event_data.get("start_time","08:00") + ":00").split(":")[:2]
            eh, em = (event_data.get("end_time","17:00") + ":00").split(":")[:2]
            st_xml = f"<startTime><hour>{int(sh)}</hour><minute>{int(sm)}</minute></startTime>"
            et_xml = f"<endTime><hour>{int(eh)}</hour><minute>{int(em)}</minute></endTime>"

        recur_xml = self._build_recurrence_xml(event_data)

        body = (
            f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<EventDetail xmlns="http://schema.broadsoft.com/xsi">'
            f'<eventDetail>'
            f'<eventName>{name}</eventName>'
            f'<startDate>{sd}</startDate>'
            f'{st_xml}{et_xml}'
            f'<endDate>{ed}</endDate>'
            f'{recur_xml}'
            f'</eventDetail></EventDetail>'
        )
        resp = requests.post(endpoint, headers=headers, data=body.encode("utf-8"), timeout=15)
        raw = resp.text
        if resp.status_code not in (200, 201):
            # Dołącz wysłany XML do wyjątku — panel debug go przechwyci
            raise Exception(f"Kod błędu: {resp.status_code}\n{raw}\n\n--- Wysłany XML ---\n{body}")
        return {"ok": True, "status": resp.status_code, "raw": raw, "xml_sent": body}

    def _build_recurrence_xml(self, event_data):
        """Buduje XML elementu <recurrence> dla EventDetail."""
        import xml.sax.saxutils as sx
        pattern = event_data.get("recur_pattern", "Nigdy")
        if pattern == "Nigdy":
            return ""

        inner = ""
        if pattern == "Dziennie":
            n = event_data.get("recur_interval", 1)
            inner = f"<recurDaily><recurInterval>{n}</recurInterval></recurDaily>"

        elif pattern == "Tygodniowo":
            n = event_data.get("recur_interval", 1)
            days = event_data.get("recur_days", [])
            days_lower = [d.lower() for d in days]
            days_xml = ""
            # BroadSoft XSI wymaga kolejności: sunday, monday, tuesday, wednesday, thursday, friday, saturday
            for d in ["sunday","monday","tuesday","wednesday","thursday","friday","saturday"]:
                days_xml += f"<{d}>{'true' if d in days_lower else 'false'}</{d}>"
            inner = f"<recurWeekly><recurInterval>{n}</recurInterval>{days_xml}</recurWeekly>"

        elif pattern == "Miesięcznie":
            n    = event_data.get("recur_interval", 1)
            mode = event_data.get("monthly_mode", "day")
            if mode == "day":
                day_num = event_data.get("monthly_day", 1)
                # BroadSoft XSI: recurMonthlyByDay
                inner = (f"<recurMonthlyByDay>"
                         f"<recurInterval>{n}</recurInterval>"
                         f"<recurDayOfTheMonth>{day_num}</recurDayOfTheMonth>"
                         f"</recurMonthlyByDay>")
            else:
                week = event_data.get("monthly_week", "First")
                day  = event_data.get("monthly_weekday", "Monday")
                # BroadSoft XSI: recurMonthlyByWeek
                inner = (f"<recurMonthlyByWeek>"
                         f"<recurInterval>{n}</recurInterval>"
                         f"<dayOfWeekInMonth>{week}</dayOfWeekInMonth>"
                         f"<dayOfWeek>{day}</dayOfWeek>"
                         f"</recurMonthlyByWeek>")

        elif pattern == "Rocznie":
            n    = event_data.get("recur_interval", 1)
            mode = event_data.get("yearly_mode", "day")
            if mode == "day":
                day_num = event_data.get("yearly_day", 1)
                month   = event_data.get("yearly_month", "January")
                # BroadSoft XSI: recurYearlyByDay
                inner = (f"<recurYearlyByDay>"
                         f"<recurInterval>{n}</recurInterval>"
                         f"<recurDayOfTheMonth>{day_num}</recurDayOfTheMonth>"
                         f"<month>{month}</month>"
                         f"</recurYearlyByDay>")
            else:
                week  = event_data.get("yearly_week", "First")
                wday  = event_data.get("yearly_weekday", "Monday")
                month = event_data.get("yearly_month", "January")
                # BroadSoft XSI: recurYearlyByWeek wymaga innej kolejności: dayOfWeek przed dayOfWeekInMonth
                inner = (f"<recurYearlyByWeek>"
                         f"<recurInterval>{n}</recurInterval>"
                         f"<dayOfWeek>{wday}</dayOfWeek>"
                         f"<dayOfWeekInMonth>{week}</dayOfWeekInMonth>"
                         f"<month>{month}</month>"
                         f"</recurYearlyByWeek>")

        # Recurrence range — BroadSoft XSI wymaga DOKŁADNIE jednego z:
        # <recurForEver/>, <recurEndDate>, <recurEndOccurrence>
        end_mode = event_data.get("recur_end_mode", "never")
        if end_mode == "count":
            range_xml = f"<recurEndOccurrence>{event_data.get('recur_end_count', 1)}</recurEndOccurrence>"
        elif end_mode == "date":
            range_xml = f"<recurEndDate>{sx.escape(event_data.get('recur_end_date', ''))}</recurEndDate>"
        else:
            # "never" → obowiązkowy element recurForEver
            range_xml = "<recurForEver/>"

        return f"<recurrence>{inner}{range_xml}</recurrence>"

    def create_schedule(self, username, password, target_user,
                        sched_type, sched_name, event_name,
                        start_time, end_time, selected_days, date_str="",
                        start_date="", end_date=""):
        """Tworzy harmonogram (Time lub Holiday) dla użytkownika.
        sched_type: 'Time' lub 'Holiday'
        """
        import base64, urllib.parse
        import xml.sax.saxutils as saxutils

        if "@" not in username:
            username = f"{username}@vpbx.plus.pl"
        if "@" not in target_user:
            target_user = f"{target_user}@vpbx.plus.pl"

        sched_path = "Time" if sched_type == "Time" else "Holiday"
        endpoint = f"{self.base_url}/user/{target_user}/profile/Schedule/{sched_path}"

        credentials  = f"{username}:{password}"
        encoded_cred = base64.b64encode(credentials.encode()).decode()
        headers = {
            "Content-Type": "application/xml",
            "Authorization": f"Basic {encoded_cred}",
            "User-Agent": "PostmanRuntime/7.32.3"
        }

        # Parse times → hour/minute
        try:
            sh, sm = start_time.split(":")
        except ValueError:
            sh, sm = "8", "0"
        try:
            eh, em = end_time.split(":")
        except ValueError:
            eh, em = "17", "0"

        start_time_xml = (
            f"<startTime>\n"
            f"          <hour>{int(sh)}</hour>\n"
            f"          <minute>{int(sm)}</minute>\n"
            f"        </startTime>"
        )
        end_time_xml = (
            f"<endTime>\n"
            f"          <hour>{int(eh)}</hour>\n"
            f"          <minute>{int(em)}</minute>\n"
            f"        </endTime>"
        )

        if sched_type == "Time":
            # Jednorazowe zdarzenie z datą LUB cykliczne (dni tygodnia)
            if start_date:
                sd = saxutils.escape(start_date)
                ed = saxutils.escape(end_date or start_date)
                event_xml = (
                    f"<timeEvent>\n"
                    f"          <name>{saxutils.escape(event_name)}</name>\n"
                    f"          <startDate>{sd}</startDate>\n"
                    f"          {start_time_xml}\n"
                    f"          {end_time_xml}\n"
                    f"          <endDate>{ed}</endDate>\n"
                    f"        </timeEvent>"
                )
            else:
                selected_days_lower = [d.lower() for d in selected_days]
                days_xml = ""
                for d in ["sunday", "monday", "tuesday", "wednesday",
                          "thursday", "friday", "saturday"]:
                    val = "true" if d in selected_days_lower else "false"
                    days_xml += f"\n              <{d}>{val}</{d}>"
                event_xml = (
                    f"<timeEvent>\n"
                    f"          <name>{saxutils.escape(event_name)}</name>\n"
                    f"          {start_time_xml}\n"
                    f"          {end_time_xml}\n"
                    f"          <recurrence>\n"
                    f"            <recurWeekly>{days_xml}\n"
                    f"            </recurWeekly>\n"
                    f"          </recurrence>\n"
                    f"        </timeEvent>"
                )
            events_tag = "timeEvents"
        else:
            # Holiday
            d_str = saxutils.escape(date_str or start_date)
            event_xml = (
                f"<holidayEvent>\n"
                f"          <name>{saxutils.escape(event_name)}</name>\n"
                f"          <startDate>{d_str}</startDate>\n"
                f"          {start_time_xml}\n"
                f"          {end_time_xml}\n"
                f"          <endDate>{d_str}</endDate>\n"
                f"        </holidayEvent>"
            )
            events_tag = "holidayEvents"

        xml_body = (
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<Schedule xmlns="http://schema.broadsoft.com/xsi">\n'
            f'    <scheduleDetail>\n'
            f'        <name>{saxutils.escape(sched_name)}</name>\n'
            f'        <{events_tag}>\n'
            f'        {event_xml}\n'
            f'        </{events_tag}>\n'
            f'    </scheduleDetail>\n'
            f'</Schedule>'
        )

        try:
            resp = requests.post(endpoint, headers=headers,
                                 data=xml_body.encode("utf-8"), timeout=15)
            if resp.status_code not in (200, 201):
                raise Exception(f"Kod błędu: {resp.status_code}\nOdpowiedź:\n{resp.text}")
            return True
        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci: {str(e)}")

    def generate_tts(self, api_key, text, voice_id, model_id="eleven_multilingual_v2"):
        """Generuje plik dźwiękowy z tekstu za pomocą API ElevenLabs.
        Zwraca plik MP3 w jakości 128 kbps / 44.1 kHz.
        """
        import requests
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json"
        }
        params = {
            "output_format": "mp3_44100_128"
        }
        data = {
            "text": text,
            "model_id": model_id
        }
        try:
            response = requests.post(url, headers=headers, json=data, params=params, timeout=30)
            if response.status_code != 200:
                try:
                    err_json = response.json()
                    detail = err_json.get("detail", response.text)
                    if isinstance(detail, dict):
                        detail = detail.get("message", response.text)
                except Exception:
                    detail = response.text
                raise Exception(f"Błąd ElevenLabs (Status {response.status_code}): {detail}")
            return response.content
        except requests.exceptions.RequestException as e:
            raise Exception(f"Błąd sieci podczas łączenia z ElevenLabs: {str(e)}")
