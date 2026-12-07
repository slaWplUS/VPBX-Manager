"""Group directory page decoding and local search."""
import re
import unicodedata
import xml.etree.ElementTree as ET
from core.forwarding import tag


def parse_directory_page(xml):
    root=ET.fromstring(xml)
    if root.tag != tag('Group'):
        raise ValueError('Nieznany format katalogu grupy.')
    def integer(name):
        value=root.findtext(tag(name))
        if value is None: return None
        try: result=int(value)
        except ValueError: raise ValueError(f'Niepoprawne stronicowanie: {name}.') from None
        if result < 0: raise ValueError(f'Niepoprawne stronicowanie: {name}.')
        return result
    nodes=root.findall(f"{tag('groupDirectory')}/{tag('directoryDetails')}")
    entries=[]
    for node in nodes:
        def text(name): return (node.findtext(tag(name)) or '').strip()
        user_id=text('userId')
        if not user_id: continue  # Contacts without an API user cannot be selected.
        name=' '.join(v for v in (text('firstNameUnicode') or text('firstName'),text('lastNameUnicode') or text('lastName')) if v)
        entries.append(dict(user_id=user_id,number=text('number'),extension=text('extension'),name=name,group=text('groupId')))
    return entries,len(nodes),integer('startIndex'),integer('totalAvailableRecords')


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold().replace('ł','l')) if not unicodedata.combining(c))


def search_directory(entries, query):
    tokens=normalize(query).split()
    digits=re.sub(r'\D','',query)
    phone_query=bool(digits) and not any(c.isalpha() for c in query)
    matches=[]
    for entry in entries:
        haystack=normalize(' '.join(entry.get(k,'') for k in ('number','name','extension','user_id')))
        phone_match=phone_query and any(digits in re.sub(r'\D','',entry.get(k,'')) for k in ('number','extension'))
        if phone_match or all(token in haystack for token in tokens): matches.append(entry)
    return matches


def directory_label(entry):
    return f"{entry['number'] or entry['extension'] or entry['user_id']} — {entry['name'] or entry['user_id']}"
