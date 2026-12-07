"""Ringing and call-filtering services (XSI User Services 3.5.3.68–3.5.3.71).

SimultaneousRingPersonal, SequentialRing, SelectiveCallAcceptance and
SelectiveCallRejection. Builders start from the last read document, so
elements this app does not edit are sent back unchanged. Criteria themselves
(times, callers) are only switched on or off here; they are created in the
operator's portal.
"""
from copy import deepcopy
import re
import xml.etree.ElementTree as ET
from core.forwarding import tag

XSI_NIL = '{http://www.w3.org/2001/XMLSchema-instance}nil'

SERVICES = {
    'SimultaneousRingPersonal': ('Dzwonienie jednoczesne',
        'Połączenie przychodzące dzwoni jednocześnie na numerze abonenta i na wskazanych numerach.'),
    'SequentialRing': ('Dzwonienie sekwencyjne',
        'Połączenie przychodzące dzwoni kolejno na wskazanych numerach. Działa według aktywnych kryteriów.'),
    'SelectiveCallAcceptance': ('Selektywne akceptowanie połączeń',
        'Przyjmuje tylko połączenia spełniające aktywne kryteria.'),
    'SelectiveCallRejection': ('Selektywne odrzucanie połączeń',
        'Odrzuca połączenia spełniające aktywne kryteria.'),
}

INCOMING = {'Ring for all Incoming Calls': 'Dzwoń przy każdym połączeniu',
            'Do not Ring if on a Call': 'Nie dzwoń, gdy abonent prowadzi rozmowę'}
MAX_SIMRING = 10
SEQ_LOCATIONS = 5
_ADDRESS = re.compile(r'^[\w.+*#@:;=-]{2,80}$')


def _root(service, xml):
    if service not in SERVICES:
        raise ValueError('Nieobsługiwana usługa.')
    root = ET.fromstring(xml)
    if root.tag != tag(service):
        raise ValueError('Odpowiedź dotyczy innej usługi.')
    return root


def _bool(node, name, default=None):
    value = (node.findtext(tag(name)) or '').strip().lower()
    if value in ('true', 'false'):
        return value == 'true'
    if default is None:
        raise ValueError(f'Odpowiedź nie zawiera poprawnej wartości {name}.')
    return default


def _criteria(root, container):
    holder = root.find(tag(container))
    rows = []
    for node in (holder.findall(tag('criteriaActivation')) if holder is not None else []):
        name = (node.findtext(tag('criteriaName')) or '').strip()
        if name:
            rows.append((name, _bool(node, 'active')))
    return rows


def _criteria_container(service):
    return 'criteriaActivations' if service.startswith('Selective') else 'criteriaActivationList'


def address(value):
    value = value.strip()
    if not _ADDRESS.match(value):
        raise ValueError(f'Niepoprawny numer: {value or "(pusty)"}')
    return value


def read(service, xml):
    root = _root(service, xml)
    result = {'criteria': _criteria(root, _criteria_container(service))}
    if service == 'SimultaneousRingPersonal':
        locations = []
        holder = root.find(tag('simRingLocations'))
        for node in (holder.findall(tag('simRingLocation')) if holder is not None else []):
            number = (node.findtext(tag('address')) or '').strip()
            if number:
                locations.append((number, _bool(node, 'answerConfirmationRequired', False)))
        result.update(active=_bool(root, 'active'),
                      incoming=(root.findtext(tag('incomingCalls')) or '').strip(),
                      locations=locations)
    elif service == 'SequentialRing':
        locations = []
        for index in range(1, SEQ_LOCATIONS + 1):
            node = root.find(tag(f'location{index}'))
            if node is None:
                locations.append(('', '', False)); continue
            locations.append(((node.findtext(tag('address')) or '').strip(),
                              (node.findtext(tag('numberOfRings')) or '').strip(),
                              _bool(node, 'answerConfirmationRequired', False)))
        result.update(base_first=_bool(root, 'ringBaseLocationFirst', False),
                      base_rings=(root.findtext(tag('baseLocationNumberOfRings')) or '').strip(),
                      continue_if_busy=_bool(root, 'continueIfBaseLocationIsBusy', False),
                      caller_may_stop=_bool(root, 'callerMayStopSearch', False),
                      locations=locations)
    return result


def _set(parent, name, text, position=None):
    node = parent.find(tag(name))
    if node is None:
        node = ET.Element(tag(name))
        parent.insert(len(parent) if position is None else position, node)
    node.attrib.pop(XSI_NIL, None)
    node.text = text
    return node


def _criteria_changes(root, service, previous, wanted):
    """Keep only changed activations; an omitted criterion stays unchanged."""
    container = root.find(tag(_criteria_container(service)))
    if container is not None:
        root.remove(container)
    names = dict(previous)
    if wanted is None:
        return []
    wanted = dict(wanted)  # accepts read()'s list of (name, active) too
    unknown = set(wanted) - set(names)
    if unknown:
        raise ValueError('Nieznane kryterium: ' + ', '.join(sorted(unknown)))
    changed = [(name, value) for name, value in wanted.items() if names[name] != value]
    if changed:
        container = ET.SubElement(root, tag(_criteria_container(service)))
        for name, value in changed:
            node = ET.SubElement(container, tag('criteriaActivation'))
            ET.SubElement(node, tag('criteriaName')).text = name
            ET.SubElement(node, tag('active')).text = str(bool(value)).lower()
    return changed


def _rings(value, label, low, high):
    value = str(value).strip()
    if not value.isdigit() or not low <= int(value) <= high:
        raise ValueError(f'{label}: podaj liczbę od {low} do {high}.')
    return str(int(value))


def build(service, original_xml, values):
    """Request body for PUT. ``values`` uses the same keys as read()."""
    previous = read(service, original_xml)
    root = deepcopy(ET.fromstring(original_xml))
    for node in list(root):
        if node.tag == tag('uri'):
            root.remove(node)
    _criteria_changes(root, service, previous['criteria'], values.get('criteria'))
    if service == 'SimultaneousRingPersonal':
        active = values['active']
        if type(active) is not bool:
            raise ValueError('Niepoprawny stan usługi.')
        if values['incoming'] not in INCOMING:
            raise ValueError('Wybierz sposób działania podczas rozmowy.')
        locations = [(address(number), bool(confirm)) for number, confirm in values['locations']]
        if len({n for n, _ in locations}) != len(locations):
            raise ValueError('Numery nie mogą się powtarzać.')
        if len(locations) > MAX_SIMRING:
            raise ValueError(f'Maksymalnie {MAX_SIMRING} numerów.')
        if active and not locations:
            raise ValueError('Podaj co najmniej jeden numer, aby włączyć dzwonienie jednoczesne.')
        _set(root, 'active', str(active).lower(), 0)
        _set(root, 'incomingCalls', values['incoming'], 1)
        old = root.find(tag('simRingLocations'))
        position = list(root).index(old) if old is not None else 2
        if old is not None:
            root.remove(old)
        holder = ET.Element(tag('simRingLocations'))
        if locations:
            for number, confirm in locations:
                node = ET.SubElement(holder, tag('simRingLocation'))
                ET.SubElement(node, tag('address')).text = number
                ET.SubElement(node, tag('answerConfirmationRequired')).text = str(confirm).lower()
        else:
            holder.set(XSI_NIL, 'true')
        root.insert(position, holder)
    elif service == 'SequentialRing':
        for name in ('base_first', 'continue_if_busy', 'caller_may_stop'):
            if type(values[name]) is not bool:
                raise ValueError('Niepoprawne ustawienia.')
        _set(root, 'ringBaseLocationFirst', str(values['base_first']).lower())
        _set(root, 'baseLocationNumberOfRings', _rings(values['base_rings'], 'Dzwonki na numerze abonenta', 2, 20))
        _set(root, 'continueIfBaseLocationIsBusy', str(values['continue_if_busy']).lower())
        _set(root, 'callerMayStopSearch', str(values['caller_may_stop']).lower())
        locations = values['locations']
        if len(locations) != SEQ_LOCATIONS:
            raise ValueError('Niepoprawna liczba lokalizacji.')
        used = [number.strip() for number, _, _ in locations if number.strip()]
        if len(set(used)) != len(used):
            raise ValueError('Numery nie mogą się powtarzać.')
        for index, (number, rings, confirm) in enumerate(locations, 1):
            node = root.find(tag(f'location{index}'))
            if node is None:
                node = ET.SubElement(root, tag(f'location{index}'))
            number = number.strip()
            addr = _set(node, 'address', address(number) if number else None, 0)
            if not number:
                addr.set(XSI_NIL, 'true')
            _set(node, 'numberOfRings', _rings(rings, f'Numer {index}: liczba dzwonków', 2, 20) if number
                 else (node.findtext(tag('numberOfRings')) or '3'))
            _set(node, 'answerConfirmationRequired', str(bool(confirm)).lower())
        # criteria activations must follow the locations in the schema
        container = root.find(tag(_criteria_container(service)))
        if container is not None:
            root.remove(container); root.append(container)
    else:
        if root.find(tag(_criteria_container(service))) is None:
            raise ValueError('Brak zmian do zapisania.')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)
