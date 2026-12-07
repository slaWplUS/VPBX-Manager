"""Services assigned to the subscriber (XSI User Services 3.5.3.1).

The subscriber's package (e.g. minimum, standard, premium) decides which
services are assigned. Screens show only the functions whose service is in
this list, so the app follows the package without hard-coding its contents.
"""
import re
import xml.etree.ElementTree as ET
from core.forwarding import tag


def key(text):
    """'Simultaneous Ring Personal', '.../simultaneousringpersonal' and
    'SimultaneousRingPersonal' all become 'simultaneousringpersonal'."""
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


def parse(xml):
    root = ET.fromstring(xml)
    if root.tag != tag('Services'):
        raise ValueError('Odpowiedź nie zawiera listy usług abonenta.')
    keys = set()
    for service in root.findall(tag('service')):
        name = service.findtext(tag('name'))
        uri = (service.findtext(tag('uri')) or '').strip().rstrip('/')
        if name:
            keys.add(key(name))
        if uri:
            keys.add(key(uri.rsplit('/', 1)[-1]))
    return frozenset(keys)


def has(assigned, service):
    """True when ``service`` is assigned. ``None`` (list unreadable) allows all."""
    return assigned is None or key(service) in assigned
