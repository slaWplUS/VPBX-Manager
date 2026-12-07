"""Simple XSI user services with an on/off state (User Services 3.5.3).

DoNotDisturb, CallWaiting, CallingLineIDDeliveryBlocking,
AnonymousCallRejection and RemoteOffice. Elements this module does not edit
(e.g. ringSplash) are preserved from the last read.
"""
from copy import deepcopy
import xml.etree.ElementTree as ET
from core.forwarding import tag

# service: (title, description, number element or None, number label)
SERVICES = {
    'DoNotDisturb': ('Nie przeszkadzać', 'Połączenia przychodzące są traktowane jak przy zajętym numerze.', None, ''),
    'CallWaiting': ('Połączenie oczekujące', 'Sygnalizuje kolejne połączenie podczas trwającej rozmowy.', None, ''),
    'CallingLineIDDeliveryBlocking': ('Ukrywanie numeru', 'Nie prezentuje numeru abonenta w połączeniach wychodzących.', None, ''),
    'AnonymousCallRejection': ('Odrzucanie połączeń anonimowych', 'Odrzuca połączenia przychodzące z zastrzeżonego numeru.', None, ''),
    'RemoteOffice': ('Praca zdalna', 'Połączenia abonenta są obsługiwane na wskazanym numerze zewnętrznym.',
                     'remoteOfficeNumber', 'Numer zdalny, np. +48123456789'),
}

# Extra on/off settings of a service: service -> [(element, label)].
OPTIONS = {
    'DoNotDisturb': [('ringSplash', 'Odtwórz dzwonek przypominający, gdy połączenie zostanie zablokowane')],
}


def read_service(service, xml):
    if service not in SERVICES:
        raise ValueError('Nieobsługiwana usługa abonenta.')
    root = ET.fromstring(xml)
    if root.tag != tag(service):
        raise ValueError('Odpowiedź dotyczy innej usługi.')
    active = (root.findtext(tag('active')) or '').strip().lower()
    if active not in ('true', 'false'):
        raise ValueError('Odpowiedź nie zawiera poprawnego stanu usługi.')
    field = SERVICES[service][2]
    options = {}
    for name, _ in OPTIONS.get(service, []):
        value = (root.findtext(tag(name)) or '').strip().lower()
        options[name] = value == 'true' if value in ('true', 'false') else None
    return {'active': active == 'true',
            'number': (root.findtext(tag(field)) or '').strip() if field else '',
            'options': options}


def service_xml(service, original_xml, active, number='', options=None):
    previous = read_service(service, original_xml)
    options = options or {}
    allowed = dict(OPTIONS.get(service, []))
    if set(options) - set(allowed) or any(type(v) is not bool for v in options.values()):
        raise ValueError('Niepoprawne ustawienia usługi.')
    if type(active) is not bool or not isinstance(number, str):
        raise ValueError('Niepoprawne ustawienia usługi.')
    field = SERVICES[service][2]
    number = number.strip()
    if any(ord(c) < 32 for c in number):
        raise ValueError('Numer nie może zawierać znaków sterujących.')
    if not field and number:
        raise ValueError('Ta usługa nie ma numeru docelowego.')
    if field and not number and (active or previous['number']):
        raise ValueError('Podaj numer. Aby wyłączyć usługę, pozostaw numer i wyłącz przełącznik.')
    root = deepcopy(ET.fromstring(original_xml))
    root.find(tag('active')).text = str(active).lower()
    if field and number:
        node = root.find(tag(field))
        if node is None:
            node = ET.Element(tag(field))
            root.insert(1, node)
        node.attrib.clear()
        node.text = number
    for name, value in options.items():
        if previous['options'].get(name) is value:
            continue
        node = root.find(tag(name))
        if node is None:
            node = ET.SubElement(root, tag(name))
        node.attrib.clear()
        node.text = str(value).lower()
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
