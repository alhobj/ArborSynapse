"""Additive classification defaults for an exact captured course identity.

Saved curriculum nodes, tags and existing configuration values are preserved.
Reads expose an effective profile without a database write or version change.
"""
from copy import deepcopy
from .curriculum import catalog
from .config import ROOT
import json

def effective(profile):
    result = deepcopy(profile)
    captured = result.get('curriculum') or {}
    if not captured.get('id') or not captured.get('version'):
        return result
    current = catalog().get(captured['id'])
    if not current or current['version'] != captured['version']:
        return result
    if captured['id'] == 'chemistry-2025':
        add_chemistree_statements(captured)
    elif captured['id'] == 'math-ai-sl-2021':
        add_hodder_subchapters(captured)
    defaults = current.get('profile', {})
    categories = result.setdefault('categories', {})
    for category, values in defaults.get('categories', {}).items():
        categories[category] = list(dict.fromkeys([*categories.get(category, []), *values]))
    for category, options in defaults.get('category_options', {}).items():
        configured = result.setdefault('category_options', {}).setdefault(category, {})
        for key, value in options.items():
            configured.setdefault(key, deepcopy(value))
    for key in ('command_category', 'vocabulary_source'):
        if key in defaults:
            result.setdefault(key, deepcopy(defaults[key]))
    return result


def add_chemistree_statements(curriculum):
    registry_path = ROOT.parent / 'tree/local-package/curriculum.json'
    try:
        registry = json.loads(registry_path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return
    if registry.get('mapId') != 'chemistree' or registry.get('mapVersion') != '2.0':
        return
    nodes = curriculum['nodes']
    ids = {node['id'] for node in nodes}
    for statement in registry['nodes']:
        identifier = statement['id']
        if identifier in ids:
            continue
        kind, number = statement['code'].split()
        code = ('S' if kind == 'Structure' else 'R') + number
        parent = 'chemistry-2025:' + code.rsplit('.', 1)[0]
        if parent in ids:
            nodes.append(dict(id=identifier, parent=parent, code=code, label=statement['title']))
            ids.add(identifier)


def add_hodder_subchapters(curriculum):
    from .render import HODDER_SPLIT, HODDER_SUBCHAPTERS

    nodes = curriculum['nodes']
    ids = {node['id'] for node in nodes}
    for ib, (code, full_title, _) in HODDER_SUBCHAPTERS.items():
        parent = f'math-ai-sl-2021:{ib}'
        if parent not in ids:
            continue
        for subchapter, title in HODDER_SPLIT.get(ib, [(code, full_title)]):
            identifier = f'math-ai-sl-2021:hodder:{subchapter}'
            if identifier not in ids:
                nodes.append(dict(id=identifier, parent=parent, code=subchapter, label=title))
                ids.add(identifier)
