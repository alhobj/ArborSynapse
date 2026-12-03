"""Load published trees directly from the AI Skill Trees catalogue."""
import csv
from functools import lru_cache
import hashlib
import io
import json
import re
from urllib.request import urlopen

from .course_setup import COURSE_SCHEMA, parse_course
from .entry import EntryError

BASE = 'https://aiskilltrees.com/trees/'


def download(path):
    with urlopen(BASE + path, timeout=12) as response:
        content = response.read(2_000_001)
    if len(content) > 2_000_000:
        raise ValueError('Filen fra AI Skill Trees er for stor.')
    return content.decode('utf-8-sig')


@lru_cache(maxsize=1)
def catalogue():
    return {item['slug']: item for item in json.loads(download('catalog.json'))['trees']
            if re.fullmatch(r'no-vgs-[a-z0-9][a-z0-9-]*', item['slug'])}


def load_profile(slug, language):
    entry = catalogue().get(slug)
    if entry is None:
        raise EntryError('Velg et fagkart fra AI Skill Trees.')
    nodes, groups, descriptions = [], {}, {}
    content = download(slug + '/tree.csv')
    for row in csv.DictReader(io.StringIO(content)):
        if row['type'] not in {'concept', 'skill', 'fact'}:
            continue
        topic = row['topic'].strip()
        if topic and topic not in groups:
            groups[topic] = 'aiskilltrees.group.' + hashlib.sha256(topic.encode()).hexdigest()[:16]
        nodes.append(dict(id=row['id'], title=row['name'], parent=groups.get(topic),
                          prerequisites=[item.strip() for item in row['depends_on'].split(';')
                                         if item.strip()]))
        descriptions[row['id']] = row['description']
    parents = [dict(id=key, title=topic) for topic, key in groups.items()]
    profile = parse_course(json.dumps(dict(schema=COURSE_SCHEMA, nodes=parents + nodes)),
                           entry['title'], '', language)
    curriculum = profile['curriculum']
    curriculum['external_source'] = dict(url=BASE + slug + '/', slug=slug,
                                         revision=hashlib.sha256(content.encode()).hexdigest(),
                                         updated=entry.get('updated', ''), author=entry.get('author', ''),
                                         license=entry.get('license', ''))
    for node in curriculum['nodes']:
        node['description'] = descriptions.get(node['id'], '')
    return profile
