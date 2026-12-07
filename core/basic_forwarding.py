"""XSI User Services 3.5.3.15, 3.5.3.17, 3.5.3.18 and 3.5.3.19."""
from copy import deepcopy
import xml.etree.ElementTree as ET
import re
from core.forwarding import tag

SERVICES = {
    'CallForwardingAlways': ('Bezwarunkowe', 'Przekierowuje połączenia bez oczekiwania na odebranie.'),
    'CallForwardingBusy': ('Przy zajętości', 'Przekierowuje połączenia, gdy centrala rozpoznaje numer jako zajęty.'),
    'CallForwardingNoAnswer': ('Przy braku odpowiedzi', 'Przekierowuje połączenia po określonej liczbie dzwonków.'),
    'CallForwardingNotReachable': ('Przy niedostępności', 'Przekierowuje połączenia, gdy telefon abonenta jest niedostępny (np. niezarejestrowany).'),
}


def read_forwarding(service, xml):
    if service not in SERVICES:
        raise ValueError('Nieobsługiwany rodzaj przekierowania.')
    root = ET.fromstring(xml)
    if root.tag != tag(service):
        raise ValueError('Odpowiedź dotyczy innej usługi przekierowania.')
    active = (root.findtext(tag('active')) or '').strip().lower()
    if active not in ('true', 'false'):
        raise ValueError('Odpowiedź nie zawiera poprawnego stanu usługi.')
    return {'active': active == 'true', 'number': (root.findtext(tag('forwardToPhoneNumber')) or '').strip(),
            'rings': (root.findtext(tag('numberOfRings')) or '').strip(),
            'ring_splash': (root.findtext(tag('ringSplash')) or '').strip()}


def forwarding_xml(service, original_xml, active, number, rings=None):
    previous = read_forwarding(service, original_xml)
    if type(active) is not bool or not isinstance(number, str):
        raise ValueError('Niepoprawne ustawienia przekierowania.')
    number = number.strip()
    if any(ord(c) < 32 for c in number):
        raise ValueError('Numer nie może zawierać znaków sterujących.')
    if not number and (active or previous['number']):
        raise ValueError('Podaj numer docelowy. Aby wyłączyć przekierowanie, pozostaw numer i wyłącz przełącznik.')
    root = deepcopy(ET.fromstring(original_xml))
    root.find(tag('active')).text = str(active).lower()
    if number:
        node = root.find(tag('forwardToPhoneNumber'))
        if node is None:
            node = ET.Element(tag('forwardToPhoneNumber'))
            root.insert(1, node)
        node.attrib.clear()
        node.text = number
    if rings is not None:
        if service != 'CallForwardingNoAnswer':
            raise ValueError('Liczbę dzwonków można zmieniać tylko przy braku odpowiedzi.')
        if isinstance(rings, bool) or not re.fullmatch(r'[0-9]+', str(rings).strip()):
            raise ValueError('Podaj nieujemną liczbę całkowitą dzwonków. Dopuszczalny zakres sprawdza centrala.')
        node = root.find(tag('numberOfRings'))
        if node is None:
            node = ET.SubElement(root, tag('numberOfRings'))
        node.attrib.clear()
        node.text = str(int(str(rings).strip()))
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
