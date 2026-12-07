"""XSI Call Center decoding and minimal agent updates (no persistence)."""
import xml.etree.ElementTree as ET

NS = 'http://schema.broadsoft.com/xsi'
def tag(name): return f'{{{NS}}}{name}'
def text(node, path, default=''):
    return (node.findtext('/'.join(tag(p) for p in path.split('/'))) or default).strip()
def root(xml, expected):
    node = ET.fromstring(xml)
    if node.tag != tag(expected):
        raise ValueError('Nieoczekiwany format odpowiedzi Call Center.')
    return node

def flag(node, path):
    return {'true': True, 'false': False, '1': True, '0': False}.get(text(node, path))

STATES = {'Sign-In': 'Zalogowany', 'Available': 'Dostępny',
          'Unavailable': 'Niedostępny', 'Wrap-Up': 'Praca po rozmowie', 'Sign-Out': 'Wylogowany'}

def queues(xml):
    return [text(n, 'serviceUserID') for n in root(xml, 'CallCenters').findall(tag('callCenter')) if text(n, 'serviceUserID')]

def profile(xml):
    n = root(xml, 'ACDProfile')
    return {key: text(n, path) for key, path in {
        'name': 'serviceInstanceProfile/name', 'number': 'serviceInstanceProfile/phoneNumber',
        'type': 'type', 'capacity': 'queueLength', 'policy': 'policy', 'routing': 'routingType'}.items()}

def agents(xml, queue_id):
    result = {}
    for cc in root(xml, 'CallCenterAgents').findall(tag('callCenter')):
        if text(cc, 'serviceUserID') != queue_id: continue
        for n in cc.findall(f'{tag("agentList")}/{tag("userDetails")}'):
            uid = text(n, 'userId')
            if uid:
                result[uid] = {'id': uid, 'name': ' '.join(filter(None, [text(n, 'firstName'), text(n, 'lastName')])),
                               'number': text(n, 'number') or text(n, 'extension')}
    return list(result.values())

def agent(xml):
    n = root(xml, 'CallCenter')
    memberships = {}
    for row in n.findall(f'{tag("callCenterList")}/{tag("callCenterDetails")}'):
        uid = text(row, 'serviceUserId')
        if uid:
            memberships[uid] = {'joined': flag(row, 'available'), 'can_leave': flag(row, 'isLogOffAllowed')}
    return {'state': text(n, 'agentACDState'), 'code': text(n, 'agentUnavailableCode'), 'memberships': memberships}

def has_agent_service(xml):
    n = root(xml, 'AgentCallCenterAssignedStatus')
    flags = [flag(n, name) for name in ('isCallCenterBasicAssigned',
             'isCallCenterStandardAssigned', 'isCallCenterPremiumAssigned')]
    if True in flags: return True
    if None in flags: raise ValueError('Niepełna odpowiedź o licencji agenta.')
    return False

def unavailable_codes(xml):
    n = root(xml, 'ACDAgentUnavailableCodes')
    enabled, required = flag(n, 'enableAgentUnavailableCodes'), flag(n, 'forceUseOfAgentUnavailableCodes')
    if enabled is None or required is None:
        raise ValueError('Nieznane zasady kodów niedostępności. Odśwież dane.')
    return {'enabled': enabled, 'required': required,
            'codes': {text(row, 'code'): text(row, 'description') for row in n.findall(f'{tag("unavailableCodes")}/{tag("unavailableCodeDetail")}')
                      if flag(row, 'active') is True and text(row, 'code')}}

def state_body(state, code='', codes=None):
    if state not in STATES: raise ValueError('Nieobsługiwany stan agenta.')
    n = ET.Element(tag('CallCenter'))
    ET.SubElement(n, tag('agentACDState')).text = state
    if state == 'Unavailable':
        if codes is None: raise ValueError('Nie pobrano zasad kodów niedostępności; zapis zablokowany.')
        if codes['required'] and (not codes['enabled'] or not code):
            raise ValueError('Centrala wymaga aktywnego kodu niedostępności.')
        if code and (not codes['enabled'] or code not in codes['codes']):
            raise ValueError('Wybrany kod niedostępności nie jest aktywny.')
        if code: ET.SubElement(n, tag('agentUnavailableCode')).text = code
    elif code:
        raise ValueError('Kod niedostępności dotyczy tylko stanu Niedostępny.')
    return ET.tostring(n, encoding='utf-8', xml_declaration=True)

def membership_body(queue_id, joined, current):
    row = current['memberships'].get(queue_id)
    if row is None: raise ValueError('Agent nie jest przypisany do tej kolejki.')
    if row['joined'] is None: raise ValueError('Nieznany stan udziału; odśwież dane.')
    if not joined and row['can_leave'] is not True:
        raise ValueError('Centrala nie zezwala na opuszczenie tej kolejki.')
    n = ET.Element(tag('CallCenter'))
    detail = ET.SubElement(ET.SubElement(n, tag('callCenterList')), tag('callCenterDetails'))
    ET.SubElement(detail, tag('serviceUserId')).text = queue_id
    ET.SubElement(detail, tag('available')).text = str(bool(joined)).lower()
    return ET.tostring(n, encoding='utf-8', xml_declaration=True)
