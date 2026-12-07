"""Bound XSI client for a single authenticated context. No writes during discovery."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from urllib.parse import quote
from core import http as requests  # shared keep-alive session
from core import call_center as cc


def user_id(value):
    return value if '@' in value else value + '@vpbx.plus.pl'

def segment(value): return quote(value, safe='@')

class CallCenterError(ValueError):
    def __init__(self, status):
        self.status = status
        hint = {401: 'Sprawdź dane logowania.', 403: 'Brak uprawnień do zasobu.',
                404: 'Zasób niedostępny lub nie istnieje.', 429: 'Limit zapytań — odczekaj przed odświeżeniem.'}.get(status, 'Nie udało się wykonać operacji.')
        super().__init__(f'HTTP {status}. {hint}')

class CallCenterClient:
    def __init__(self, base_url, username, password, target):
        self.base_url = base_url.rstrip('/')
        self.auth = (user_id(username), password)
        self.target = user_id(target)

    def request(self, path, method='GET', params=None, body=None):
        try:
            response = requests.request(method, self.base_url + path, auth=self.auth,
                headers={'Accept': 'application/xml', 'Content-Type': 'application/xml; charset=UTF-8',
                         'User-Agent': 'PostmanRuntime/7.32.3'}, params=params, data=body, timeout=15)
        except requests.RequestException:
            raise ValueError('Błąd połączenia lub przekroczony czas oczekiwania. Wynik zapisu może być niepotwierdzony; odśwież dane.') from None
        if not 200 <= response.status_code < 300: raise CallCenterError(response.status_code)
        return response.text

    def user_path(self, uid, suffix): return '/user/' + segment(user_id(uid)) + '/' + suffix
    def queue_path(self, qid, suffix): return '/callcenter/' + segment(qid) + '/' + suffix

    def _relationships(self):
        found, checks = {}, []
        for role in ('Agent', 'Supervisor'):
            try:
                ids = cc.queues(self.request(self.user_path(self.target, 'directories/CallCenters'), params={'user': role}))
                checks.append(f'{role}: dostęp potwierdzony, kolejek: {len(ids)}.')
                for qid in ids: found.setdefault(qid, {'id': qid, 'roles': []})['roles'].append(role)
            except Exception as exc: checks.append(f'{role}: {exc}')
        # The CallCenters directory can omit queues the agent has left
        # (available=false). Assignments in services/CallCenter are complete,
        # so a left queue stays selectable and can be joined again.
        try:
            members = self.get_agent(self.target)['memberships']
            left = sum(1 for m in members.values() if m['joined'] is False)
            checks.append(f'Przypisania agenta: kolejek: {len(members)}, w tym poza kolejką (możliwe dołączenie): {left}.')
            for qid, member in members.items():
                row = found.setdefault(qid, {'id': qid, 'roles': []})
                if 'Agent' not in row['roles']: row['roles'].insert(0, 'Agent')
                row['joined'] = member['joined']
        except Exception as exc: checks.append(f'Przypisania agenta: {exc}')
        return found, checks

    def get_group_directory(self):
        # Reuse the existing complete, paginated directory reader.
        from core.api_client import VPBXClient
        client = VPBXClient()
        client.base_url = self.base_url
        return client.get_group_directory(*self.auth, self.target)

    def discover(self, scope='assigned'):
        if scope not in ('assigned', 'group'):
            raise ValueError('Nieznany zakres listy kolejek.')
        # A failed/incomplete directory must not silently fall back to the
        # subscriber's assignments and present them as the group inventory.
        directory = self.get_group_directory() if scope == 'group' else None
        found, checks = self._relationships()
        if directory is not None:
            found = {entry['user_id']: {'id': entry['user_id'],
                     'roles': found.get(entry['user_id'], {}).get('roles', []),
                     'joined': found.get(entry['user_id'], {}).get('joined'),
                     'name': entry['name'], 'number': entry['number'], 'source': 'group'}
                     for entry in directory}
        def enrich(row):
            try:
                row.update(cc.profile(self.request(self.queue_path(row['id'], 'profile'))))
                row['profile_error'] = ''
            except Exception as exc: row['profile_error'] = str(exc)
            return row
        with ThreadPoolExecutor(max_workers=3) as pool:
            rows = list(pool.map(enrich, found.values()))
        if directory is not None:
            errors = Counter(row['profile_error'] for row in rows if row['profile_error'])
            # A normal subscriber can return 401/403/404 for a Call Center
            # profile. Do not invent a queue or infer its type from its name.
            rows = [row for row in rows if not row['profile_error'] or row['roles']]
            checks.insert(0, f'Katalog grupy: {len(found)} wpisów; rozpoznane kolejki: {len(rows)}. Standard i Premium bez filtrowania typu.')
            if errors:
                checks.append('Profile Call Center nieodczytane (w katalogu są też zwykli abonenci):\n' +
                              '\n'.join(f'{count} × {error}' for error, count in errors.items()))
            checks.append('Zakres obejmuje wpisy udostępnione w katalogu grupy. Ukrytych wpisów i niedostępnych profili API nie można potwierdzić jako kolejek.')
        rows.sort(key=lambda item: (item.get('name', '').casefold(), item['id']))
        return rows, checks

    def list_agents(self, row):
        if row.get('source') == 'group':
            return self.group_agents(row['id'])
        result = {'agents': [], 'errors': []}
        if 'Supervisor' in row['roles']:
            try:
                result['agents'] = cc.agents(self.request(self.user_path(self.target, 'directories/Agents'),
                                                        params={'callcenter': row['id']}), row['id'])
            except Exception as exc: result['errors'].append(f'Agenci: {exc}')
        if 'Agent' in row['roles'] and not any(a['id'] == self.target for a in result['agents']):
            result['agents'].append({'id': self.target, 'name': 'Bieżący abonent', 'number': '',
                                     'joined': row.get('joined')})
        return result

    def group_agents(self, queue_id):
        """Resolve actual memberships with administrator credentials, never roles.

        Explicit refresh only: do not repeat a group scan in the queue polling loop.
        """
        try:
            entries = {user_id(e['user_id']): e for e in self.get_group_directory()}
        except Exception as exc:
            return {'agents': None, 'errors': [f'Lista agentów niedostępna: {exc}']}
        def inspect(item):
            uid, entry = item
            try:
                assigned = self.request(self.user_path(uid, 'services/agentCallCenterAssignedStatus'))
                if not cc.has_agent_service(assigned): return None, None
                data = self.get_agent(uid)
                if queue_id not in data['memberships']: return None, None
                return {'id': uid, 'name': entry['name'], 'number': entry['number'] or entry.get('extension', ''),
                        'state': data['state'], 'joined': data['memberships'][queue_id]['joined']}, None
            except Exception as exc:
                return None, str(exc)
        with ThreadPoolExecutor(max_workers=3) as pool:
            checked = list(pool.map(inspect, entries.items()))
        agents = sorted([a for a, error in checked if a is not None], key=lambda a:(a['name'].casefold(),a['id']))
        errors = Counter(error for a, error in checked if error)
        messages = []
        if errors:
            messages.append('Lista agentów jest częściowa — nie odczytano danych ' +
                            str(sum(errors.values())) + ' abonentów. ' +
                            '; '.join(f'{count} × {error}' for error,count in errors.items()))
        return {'agents': agents, 'errors': messages}

    def get_agent(self, uid):
        return cc.agent(self.request(self.user_path(uid, 'services/CallCenter')))

    def get_codes(self, uid):
        p = cc.root(self.request(self.user_path(uid, 'profile')), 'Profile')
        group = cc.text(p, 'details/groupId')
        provider = cc.text(p, 'details/serviceProvider')
        enterprise = cc.text(p, 'details/enterpriseId')
        if not group or not (enterprise or provider): raise ValueError('Brak identyfikatora grupy/organizacji w profilu agenta.')
        path = '/group/' + segment(group) + '/services/CallCenter/UnavailableCodes'
        params = {'enterpriseId': enterprise} if enterprise else {'serviceProviderId': provider}
        try: xml = self.request(path, params=params)
        except CallCenterError as exc:
            # Profile may put the enterprise identifier in serviceProvider.
            # Only a rejected parameter set permits this read-only alternative.
            if enterprise or exc.status != 400: raise
            xml = self.request(path, params={'enterpriseId': provider})
        return cc.unavailable_codes(xml)

    def agent_details(self, uid):
        data = self.get_agent(uid)
        try: codes, error = self.get_codes(uid), ''
        except Exception as exc: codes, error = None, str(exc)
        return data, codes, error

    def update_state(self, uid, expected, state, code='', queue_id=None):
        current = self.get_agent(uid)
        if queue_id is not None and queue_id not in current['memberships']:
            raise ValueError('Agent nie jest już przypisany do wybranej kolejki. Odśwież listę agentów.')
        if (current['state'], current['code']) != (expected['state'], expected['code']):
            raise ValueError('Stan agenta zmienił się w centrali. Odśwież przed zapisem.')
        codes = self.get_codes(uid) if state == 'Unavailable' else None
        body = cc.state_body(state, code, codes)
        params = {'validateSignOut': 'true'} if state == 'Sign-Out' else None
        try:
            self.request(self.user_path(uid, 'services/CallCenter'), 'PUT', params, body)
        except CallCenterError as exc:
            if state == 'Sign-Out' and exc.status in (400, 409):
                try:
                    last = cc.queues(self.request(self.user_path(uid, 'directories/CallCenters'),
                                                  params={'user': 'Agent', 'onlyLastStaffing': 'true'}))
                except Exception:
                    last = []
                if last:
                    raise ValueError(f'Wylogowanie odrzucone: agent jest ostatnim obsługującym w {len(last)} kolejce/kolejkach. Zapewnij zastępstwo i odśwież stan.') from None
            raise
        return self.get_agent(uid)

    def update_membership(self, uid, queue_id, expected, joined):
        current = self.get_agent(uid)
        if current['memberships'].get(queue_id) != expected['memberships'].get(queue_id):
            raise ValueError('Udział agenta zmienił się w centrali. Odśwież przed zapisem.')
        body = cc.membership_body(queue_id, joined, current)
        self.request(self.user_path(uid, 'services/CallCenter'), 'PUT', body=body)
        return self.get_agent(uid)
