"""Normalize schedule responses and edit existing criterion XML without losing extra fields."""
import json
from copy import deepcopy
import xml.etree.ElementTree as ET

NS = 'http://schema.broadsoft.com/xsi'
XSI = 'http://www.w3.org/2001/XMLSchema-instance'
ET.register_namespace('', NS)
ET.register_namespace('xsi', XSI)


def scalar(value, default=''):
    return value.get('$', default) if isinstance(value, dict) else (value if value is not None else default)


def parse_schedules(raw):
    data = json.loads(raw) if isinstance(raw, str) else raw
    schedules = {}
    def walk(obj):
        if isinstance(obj, dict):
            for key, kind in (('timeSchedule', 'Time'), ('holidaySchedule', 'Holiday')):
                entries = obj.get(key, [])
                for entry in entries if isinstance(entries, list) else [entries]:
                    if not isinstance(entry, dict):
                        continue
                    name, level = scalar(entry.get('name')), scalar(entry.get('level'), 'User')
                    if name and level in ('User', 'Group'):
                        schedules[(kind, level, name)] = (kind, level, name)
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)
    walk(data)
    return sorted(schedules.values())


def tag(name):
    return f'{{{NS}}}{name}'


def read_criterion(xml):
    root = ET.fromstring(xml)
    criteria = root.find(tag('criteria'))
    if criteria is None or root.tag != tag('CallForwardingSelectiveCriteria'):
        raise ValueError('Nieznany format reguły. Edycja została zablokowana.')
    source = criteria.find(tag('criteriaFromDn'))
    if source is None:
        raise ValueError('Brak warunków numerów źródłowych w odpowiedzi.')
    def schedule(key):
        element = criteria.find(tag(key))
        if element is None or not element.findtext(tag('name')):
            return None
        return (element.findtext(tag('level'), 'User'), element.findtext(tag('name')))
    return dict(name=criteria.findtext(tag('criteriaName'), ''),
                forwarding=root.findtext(tag('forwardToNumberSelection'), ''),
                number=root.findtext(tag('forwardToPhoneNumber'), ''),
                source=source.findtext(tag('fromDnCriteriaSelection'), ''),
                anonymous=source.findtext(tag('includeAnonymousCallers')) == 'true',
                unavailable=source.findtext(tag('includeUnavailableCallers')) == 'true',
                numbers=[item.text or '' for item in source.findall(f"{tag('phoneNumberList')}/{tag('phoneNumber')}")],
                time=schedule('timeSchedule'), holiday=schedule('holidaySchedule'))


def update_criterion_xml(original, values):
    read_criterion(original)  # Reject unsupported structures before any mutation.
    previous = read_criterion(original)
    root = deepcopy(ET.fromstring(original))
    criteria = root.find(tag('criteria'))
    source = criteria.find(tag('criteriaFromDn'))
    def set_value(parent, name, text):
        node = parent.find(tag(name))
        if node is None:
            node = ET.Element(tag(name))
            if parent is root and name == 'forwardToPhoneNumber':
                parent.insert(1, node)
            else:
                parent.append(node)
        node.attrib.clear(); node.text = str(text)
        return node
    if values['forwarding'] not in ('Forward To Default Number', 'Forward To Specified Number', 'Do not forward'):
        raise ValueError('Nieznany sposób przekierowania.')
    if values['source'] not in ('Any', 'Specified Only'):
        raise ValueError('Nieznany warunek numerów źródłowych.')
    if values['forwarding'] == 'Forward To Specified Number' and not values['number'].strip():
        raise ValueError('Podaj numer docelowy.')
    numbers = list(dict.fromkeys(n.strip() for n in values['numbers'] if n.strip()))
    if len(numbers) > 12:
        raise ValueError('Jedna reguła może zawierać maksymalnie 12 numerów.')
    if values['source'] == 'Specified Only' and not numbers and not (values['anonymous'] or values['unavailable']):
        # Keep advanced caller conditions if they were already set in the original rule.
        if not any(source.findtext(tag(k)) == 'true' for k in ('includeInternalCallers', 'includeExternalCallers')):
            raise ValueError('Wybierz numery lub rodzaj dzwoniących.')
    set_value(root, 'forwardToNumberSelection', values['forwarding'])
    if values['number'].strip():
        set_value(root, 'forwardToPhoneNumber', values['number'].strip())
    for key, field in (('timeSchedule', 'time'), ('holidaySchedule', 'holiday')):
        if values[field] == previous[field]:
            continue
        node = criteria.find(tag(key))
        if node is None:
            node = ET.Element(tag(key)); criteria.insert(1 if field == 'time' else 2, node)
        node.clear()
        if values[field]:
            level, name = values[field]
            set_value(node, 'level', level); set_value(node, 'name', name)
        else:
            node.set(f'{{{XSI}}}nil', 'true')
    set_value(source, 'fromDnCriteriaSelection', values['source'])
    set_value(source, 'includeAnonymousCallers', str(values['anonymous']).lower())
    set_value(source, 'includeUnavailableCallers', str(values['unavailable']).lower())
    node = source.find(tag('phoneNumberList'))
    if node is None:
        node = ET.SubElement(source, tag('phoneNumberList'))
    node.clear()
    if numbers:
        for number in numbers:
            ET.SubElement(node, tag('phoneNumber')).text = number
    else:
        node.set(f'{{{XSI}}}nil', 'true')
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def parse_activations(raw):
    """Return service state separately from per-rule states; missing is unknown."""
    data = json.loads(raw) if isinstance(raw, str) else raw
    root = data.get('CallForwardingSelective', data)
    def boolean(item):
        item = scalar(item, None)
        if item is True or item == 'true': return True
        if item is False or item == 'false': return False
        return None
    states = {}
    def walk(obj):
        if isinstance(obj, dict):
            name = scalar(obj.get('criteriaName'))
            if name:
                states[name] = boolean(obj.get('active'))
            for child in obj.values(): walk(child)
        elif isinstance(obj, list):
            for child in obj: walk(child)
    walk(root.get('criteriaActivations', {}))
    return boolean(root.get('active')), states


def activation_xml(names, active):
    if type(active) is not bool or not names:
        raise ValueError('Wybierz reguły i poprawny stan aktywności.')
    root = ET.Element(tag('CallForwardingSelective'))
    activations = ET.SubElement(root, tag('criteriaActivations'))
    for name in dict.fromkeys(names):
        if not isinstance(name, str) or not name.strip():
            raise ValueError('Nazwa reguły nie może być pusta.')
        item = ET.SubElement(activations, tag('criteriaActivation'))
        ET.SubElement(item, tag('criteriaName')).text = name
        ET.SubElement(item, tag('active')).text = str(active).lower()
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def service_notice(active):
    if active is False:
        return ' Usługa przekierowań selektywnych jest wyłączona — aktywne reguły nie przekierują połączeń.'
    if active is None:
        return ' Stan usługi przekierowań selektywnych nie został odczytany.'
    return ''
