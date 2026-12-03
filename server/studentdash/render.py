from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
from html import escape
from urllib.parse import quote
import json
import shutil
import re

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .analytics import build_dashboard
from .learning import learner_context, completed_tickets
from .config import ROOT
from .excel import read_workbook, WorkbookError
from .workspace import Workspace
from .freshness import fingerprints
from .language import translator


def template_environment():
    env = Environment(loader=FileSystemLoader(ROOT / 'templates'),
                       autoescape=select_autoescape(['html']), trim_blocks=True, lstrip_blocks=True)
    env.globals['tr'] = translator('en')
    return env


def safe_export_label(label, fallback):
    """Keep labels readable and usable on Windows and SharePoint."""
    label = re.sub(r'[<>:"/\\|?*#%\x00-\x1f]', '-', label).strip(' .')
    if not label or re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', label, re.I):
        return fallback
    return label[:150].rstrip(' .')


def student_report_filename(student):
    return safe_export_label(f'{student.name} {student.class_name}', f'Student {student.id}') + '.html'


def saved_dashboard_paths(output, class_id):
    if output is None or not class_id:
        return {}
    try:
        manifest = json.loads((Path(output) / 'generation.json').read_text(encoding='utf-8'))
        if manifest.get('class_id') != class_id:
            return {}
        saved = manifest.get('student_paths', {})
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(saved, dict):
        return {}
    return {
        sid: name for sid, name in saved.items()
        if isinstance(name, str) and '/' in name and '\\' not in name
        and len(name.split('/')) == 2 and all(part not in {'', '.', '..'} for part in name.split('/'))
        and name.endswith('.html')
    }


def dashboard_filenames(data, output=None):
    if not data.learning_settings.get('class_based'):
        return {sid: f'student{sid}.html' for sid in data.students}
    names = {sid: student_report_filename(student) for sid, student in data.students.items()}
    counts = {}
    for name in names.values():
        counts[name.casefold()] = counts.get(name.casefold(), 0) + 1
    saved = saved_dashboard_paths(output, data.learning_settings.get('class_id'))
    reserved = {name.split('/')[0].casefold() for name in saved.values()}
    paths = {}
    for sid, name in names.items():
        if sid in saved:
            paths[sid] = saved[sid]
            continue
        if counts[name.casefold()] > 1 or ' [' in name or name[:-5].casefold() in reserved:
            name = f'{name[:-5]} [{sid}].html'
        paths[sid] = f'{name[:-5]}/{name}'
    return paths


# Hodder Education, Fannon et al., ISBN 9781510462374 (chapter sequence).
# https://eld.bl.uk/catalog/020421138
HODDER_CHAPTERS = (
    ('Exponents and logarithms', '1.1 1.5'),
    ('Sequences', '1.2 1.3 1.4'),
    ('Functions', '2.2 2.3 2.4'),
    ('Coordinate geometry', '2.1'),
    ('Geometry and trigonometry', '3.1 3.2 3.3'),
    ('Statistics', '4.1 4.2 4.3 4.4'),
    ('Probability', '4.5 4.6'),
    ('Probability distributions', '4.7 4.8 4.9'),
    ('Differentiation', '5.1 5.2 5.3 5.4'),
    ('Integration', '5.5'),
    ('Number and finance', '1.6 1.7'),
    ('Solving equations with technology', '1.8'),
    ('Mathematical models', '2.5 2.6'),
    ('Geometry', '3.4 3.5 3.6'),
    ('Hypothesis testing', '4.10 4.11'),
    ('Applications of calculus', '5.6 5.7 5.8'),
)


HODDER_SUBCHAPTERS = {
    "1.1": ("1B", "Operations with numbers in the form a × 10ᵏ", "Working with scientific notation"),
    "1.2": ("2A", "Arithmetic sequences and series", "Arithmetic sequences and series"),
    "1.3": ("2B", "Geometric sequences and series", "Geometric sequences and series"),
    "1.4": ("2C", "Financial applications of geometric sequences and series", "Financial applications of sequences"),
    "1.5": ("1A / 1C", "Laws of exponents / Logarithms", "Exponents and logarithms"),
    "1.6": ("11A", "Approximation", "Approximation"),
    "1.7": ("11B", "Further financial mathematics", "Further financial mathematics"),
    "1.8": ("12A / 12B", "Systems of linear equations / Polynomial equations", "Systems and polynomial equations"),
    "2.1": ("4A", "Equations of straight lines in two dimensions", "Equations of straight lines"),
    "2.2": ("3A", "Concept of a function", "Concept of a function"),
    "2.3": ("3B", "Sketching graphs", "Sketching graphs"),
    "2.4": ("3B", "Sketching graphs", "Graph features and intersections"),
    "2.5": ("13A–13E", "Linear models / Quadratic models / Exponential models / Direct and inverse variation and cubic models / Sinusoidal models", "Families of mathematical models"),
    "2.6": ("13F", "Modelling skills", "Modelling skills"),
    "3.1": ("4B / 5A", "Three-dimensional coordinate geometry / Volumes and surface areas of three-dimensional solids", "3D distances, volumes and areas"),
    "3.2": ("5B", "Rules of trigonometry", "Rules of trigonometry"),
    "3.3": ("5C", "Applications of trigonometry", "Applications of trigonometry"),
    "3.4": ("14A", "Arcs and sectors", "Arcs and sectors"),
    "3.5": ("14B", "Voronoi diagrams", "Equal-distance boundaries"),
    "3.6": ("14B", "Voronoi diagrams", "Voronoi diagrams"),
    "4.1": ("6A", "Sampling", "Sampling"),
    "4.2": ("6C", "Presenting data", "Presenting data"),
    "4.3": ("6B", "Summarizing data", "Summarizing data"),
    "4.4": ("6D", "Correlation and regression", "Correlation and regression"),
    "4.5": ("7A", "Introduction to probability", "Introduction to probability"),
    "4.6": ("7B", "Probability techniques", "Probability techniques"),
    "4.7": ("8A", "Discrete random variables", "Discrete random variables"),
    "4.8": ("8B", "Binomial distribution", "Binomial distribution"),
    "4.9": ("8C", "The normal distribution", "The normal distribution"),
    "4.10": ("15C", "Spearman’s rank correlation", "Spearman’s rank correlation"),
    "4.11": ("15A / 15B", "Chi-squared tests / t-tests", "Chi-squared tests / t-tests"),
    "5.1": ("9A", "Limits and derivatives", "Limits and derivatives"),
    "5.2": ("9B", "Graphical interpretation of derivatives", "Interpreting derivative graphs"),
    "5.3": ("9C", "Finding an expression for the derivative", "Finding the derivative"),
    "5.4": ("9D", "Tangents and normals at a given point and their equations", "Tangents and normals"),
    "5.5": ("10A / 10B", "Anti-differentiation / Definite integration and the area under a curve", "Integration and area under a curve"),
    "5.6": ("16A", "Maximum and minimum points", "Maximum and minimum points"),
    "5.7": ("16B", "Optimization", "Optimization"),
    "5.8": ("16C", "Trapezoidal rule", "Trapezoidal rule"),
}


HODDER_SPLIT = {
    '1.5': [('1A', 'Laws of exponents'), ('1C', 'Logarithms')],
    '1.8': [('12A', 'Systems of linear equations'), ('12B', 'Polynomial equations')],
    '2.5': [('13A', 'Linear models'), ('13B', 'Quadratic models'), ('13C', 'Exponential models'),
            ('13D', 'Direct and inverse variation and cubic models'), ('13E', 'Sinusoidal models')],
    '3.1': [('4B', 'Three-dimensional coordinate geometry'),
            ('5A', 'Volumes and surface areas of three-dimensional solids')],
    '4.11': [('15A', 'Chi-squared tests'), ('15B', 't-tests')],
    '5.5': [('10A', 'Anti-differentiation'), ('10B', 'Definite integration and the area under a curve')],
}


def hodder_graph(graph):
    groups = [dict(id=f'hodder-{number}', code=f'Chapter {number}', title=title)
              for number, (title, _) in enumerate(HODDER_CHAPTERS, 1)]
    nodes, source_to_cards = {}, {}
    for source in graph['nodes']:
        ib = source['id']
        if source['kind'] != 'section':
            continue
        code, full_title, title = HODDER_SUBCHAPTERS[ib]
        cards = [(code, full_title, title)] if ib not in HODDER_SPLIT else [
            (code, full_title, full_title if len(full_title) <= 58 else '3D volumes and surface areas')
            for code, full_title in HODDER_SPLIT[ib]
        ]
        source_to_cards[ib] = [code for code, _, _ in cards]
        for code, full_title, title in cards:
            key = f'hodder-{int(code[:-1])}'
            node = nodes.setdefault(code, dict(id=code, code=code, title=title, full_title=full_title,
                                               kind='section', group=key, level=source.get('level'),
                                               learning_node=code, ib_codes=[]))
            node['ib_codes'].append(ib)
    edges = {}
    for edge in graph['edges']:
        if edge['kind'] != 'reference':
            continue
        start, end = (source_to_cards.get(edge[key], []) for key in ('source', 'target'))
        if len(start) == len(end) == 1 and start != end:
            edges[start[0], end[0]] = dict(edge, source=start[0], target=end[0])
    ordered = sorted(nodes.values(), key=lambda n: (int(n['code'][:-1]), n['code'][-1]))
    return dict(graph, groups=groups, nodes=ordered, edges=list(edges.values()), hodder=True)


def hodder_marks(data, sid, nodes):
    from .curriculum import ancestors, node_index
    index = node_index(data.curriculum)
    cards_by_link = {}
    for node in nodes:
        for code in node['ib_codes']:
            cards_by_link.setdefault(f'math-ai-sl-2021:{code}', set()).add(node['code'])
    marks, seen = {}, set()
    for result in data.question_results:
        key = (result.assessment_id, result.question_id)
        if result.student_id != sid or result.status != 'graded' or result.score is None or key in seen:
            continue
        seen.add(key)
        links = data.question_curriculum.get(result.question_id, [])
        cards = {card for link in links if link in index for parent in ancestors(index, link)
                 for card in cards_by_link.get(parent, ())}
        explicit = {link.rsplit(':', 1)[-1] for link in links if link in index
                    and link.startswith('math-ai-sl-2021:hodder:')}
        if explicit:
            cards = explicit
        if not cards:
            continue
        code = next(iter(cards)) if len(cards) == 1 else ' / '.join(sorted(cards))
        question = data.questions[result.question_id]
        assessment = data.assessments[result.assessment_id]
        total = marks.setdefault(code, dict(score=0, maximum=0, count=0, assessments={}))
        evidence = total['assessments'].setdefault(
            assessment.id,
            dict(name=assessment.name, type=assessment.assessment_type, date=assessment.date.isoformat(), questions=[]),
        )
        evidence['questions'].append(dict(number=question.number, score=result.score, maximum=question.marks))
        total['score'] += result.score
        total['maximum'] += question.marks
        total['count'] += 1
    for total in marks.values():
        total['assessments'] = list(total['assessments'].values())
    return marks


def load_hodder_graph():
    path = ROOT / 'resources' / 'ib-math-ai-sl' / 'syllabus-graph.json'
    return hodder_graph(json.loads(path.read_text(encoding='utf-8')))


def course_tree_files(data, sid, report_name):
    curriculum = data.curriculum or {}
    if curriculum.get('id') != 'custom-course':
        return {}
    from .course_setup import course_nodes
    from .curriculum import ancestors, evidence_by_node, node_index
    index = node_index(curriculum)
    questions, seen = {}, set()
    for result in data.question_results:
        key = (result.assessment_id, result.question_id)
        if result.student_id != sid or result.status != 'graded' or result.score is None or key in seen:
            continue
        question = data.questions[result.question_id]
        if not question.marks:
            continue
        seen.add(key)
        assessment = data.assessments[result.assessment_id]
        row = dict(assessment_id=assessment.id, assessment=assessment.name,
                   date=assessment.date.isoformat(), number=question.number,
                   score=result.score, maximum=question.marks)
        topics = {parent for node in data.question_curriculum.get(question.id, [])
                  if node in index for parent in ancestors(index, node)}
        for node_id in topics:
            questions.setdefault(node_id, []).append(row)
    return {'course-tree.html': template_environment().get_template('course_tree.html').render(
        curriculum=curriculum, nodes=course_nodes(curriculum), back=quote(report_name),
        evidence=evidence_by_node(data, sid), questions=questions,
        practice=data.learning_settings.get('course_practice', {}),
        covered=data.learning_settings.get('covered_course_topics', []),
        node_labels={node['id']: node['label'] for node in curriculum['nodes']})}


def math_tree_files(data, sid, report_name):
    if (data.curriculum or {}).get('id') != 'math-ai-sl-2021':
        return {}
    root = ROOT / 'resources' / 'ib-math-ai-sl'
    page = (root / 'syllabus-graph.html').read_text(encoding='utf-8')
    graph = load_hodder_graph()
    covered = set(data.learning_settings.get('covered_math_topics', []))
    marks = hodder_marks(data, sid, graph['nodes'])
    files = {
        'math-marks.js': 'window.mathAssessmentMarks = ' + json.dumps(marks, ensure_ascii=True, allow_nan=False) + ';',
        'completed-nodes.js': 'window.mathCoveredTopics = ' + json.dumps([
            node['id'] for node in graph['nodes'] if node['id'] in covered
        ]) + ';',
        'math-syllabus.js': 'window.mathSyllabus = ' + json.dumps(graph, ensure_ascii=True) + ';',
        'syllabus-graph.js': (ROOT / 'tools/assets/syllabus-graph.js').read_text(encoding='utf-8'),
    }
    for asset in ('syllabus-graph.css', 'skills-practice.css', 'learning.css', 'math-theme.css'):
        files[asset] = (root / asset).read_text(encoding='utf-8')
    for asset in ('learning-catalog.js', 'learning.js'):
        page = page.replace(f'<script src="{asset}"></script>', '')
    page = re.sub(r'<script type="application/json" id="graph-data">.*?</script>',
                  '<script src="math-syllabus.js"></script><script src="math-marks.js"></script><script src="completed-nodes.js"></script>',
                  page, count=1, flags=re.S)
    page = page.replace('<a href="math-practice.html">← Practice hub</a>',
                        f'<a href="{quote(report_name)}">← Assessment report</a>')
    page = page.replace('trace its connections and find practice', 'trace its connections and see assessment marks')
    page = page.replace('Mathematics AI SL syllabus graph', 'Math AI SL · Hodder chapters')
    page = page.replace('Topic group', 'Hodder chapter').replace('All groups', 'All chapters')
    page = page.replace('Find a code or topic', 'Find a chapter or topic')
    page = page.replace('Solid arrows show explicit guide references; dashed lines show where a part belongs. A reference is not a prerequisite. Colours identify topic groups.',
                        'Topics are placed in the closest Hodder chapter. Some topics are taught in more than one chapter.')
    page = re.sub(r'<details><summary>Accessible list of all syllabus parts</summary>.*?</details>',
                  '', page, count=1, flags=re.S)
    page = re.sub(r'<p class="eyebrow">.*?</p>', '', page, count=1, flags=re.S)
    page = re.sub(r'(<h1>.*?</h1>)\s*<p>.*?</p>', r'\1', page, count=1, flags=re.S)
    page = re.sub(r'<footer\b[^>]*>.*?</footer>', '', page, flags=re.S)
    files['mathtree.html'] = page
    return files


def render_student(data, sid, include_examples=True, state=None, **context):
    if data.learning_settings.get('class_based') or data.learning_settings.get('metadata_only'):
        from .metadata_report import evidence
        student = build_dashboard(data, sid, False, workspace_state=state)
        from .assessment_types import filtered, type_options
        types = type_options((a.assessment_type for a in student.history), translator((data.curriculum or {}).get('language')))
        reports = []
        for kind in ['', *types]:
            selected = filtered(data, kind)
            view = build_dashboard(selected, sid, False, workspace_state=state)
            reports.append(dict(kind=kind, student=view, report=evidence(selected, sid)))
        curriculum = data.curriculum or {}
        return template_environment().get_template('metadata_student.html').render(
            student=student, reports=reports, assessment_types=types,
            show_grades=data.learning_settings.get('grade_scale', 7) != 0,
            class_name=data.students[sid].class_name,
            student_name=data.students[sid].name,
            course_label=curriculum.get("label"), language=curriculum.get("language", "en"),
            tr=translator(curriculum.get("language")), **context)
    context.setdefault('resource_base', '/practice/')
    context['learning_context'] = learner_context(data, sid, state, context.pop('completed_tickets', []))
    student = build_dashboard(data, sid, include_examples, workspace_state=state)
    views = [student] + [build_dashboard(data, sid, include_examples, aid, state)
                         for aid, _ in student.assessment_options]
    return template_environment().get_template('student.html').render(student=student, views=views, **context)


def chemistry_tree_builder(workbook):
    """Load the class mappings and built assets once for the whole export."""
    from datetime import datetime, timezone
    from uuid import NAMESPACE_URL, uuid5
    from .entry import read_document
    from .local_tree import assessment_catalog, evidence, read_json
    from .tree_export import chemistry_covered_topics, choices, standalone_tree

    doc = read_document(workbook)
    viewer = ROOT.parent / 'tree/local-package'
    try:
        registry = read_json(viewer / 'curriculum.json')
        css = (viewer / 'standalone/tree.css').read_text(encoding='utf-8')
        script = (viewer / 'standalone/tree.js').read_text(encoding='utf-8')
    except OSError as exc:
        raise WorkbookError('The Chemistree viewer is missing. Restart ArborSynapse to build it.') from exc
    mapping = {row['question']['id']: row['selected'] for row in choices(doc, registry) if row['selected']}
    generated_at = datetime.fromtimestamp(workbook.stat().st_mtime, timezone.utc).isoformat().replace('+00:00', 'Z')

    def files(data, sid, report_name):
        results = dict(schemaVersion='1.0', mapId=registry['mapId'], mapVersion=registry['mapVersion'],
                       packageId=str(uuid5(NAMESPACE_URL, f"arborsynapse:{doc['id']}:{sid}")),
                       revision=1, generatedAt=generated_at, evidence=evidence(data, sid, mapping, registry),
                       assessments=assessment_catalog(data, sid))
        results['coveredTopics'] = chemistry_covered_topics(doc, registry)
        return {
            'chemistree.html': standalone_tree(quote(report_name), css, script, results),
            'tree.css': css,
            'tree.js': script,
            'tree-marks.js': 'window.chemistreeResults = ' + json.dumps(results, ensure_ascii=True, allow_nan=False) + ';',
        }

    return files


def generate_dashboards(config, include_examples=True):
    state = Workspace(config.workspace).export_state()
    source_versions = fingerprints(config, state)
    data = read_workbook(config.workbook)
    # Render every page before touching existing output. No workbook object reaches Jinja.
    pages, assets = {}, {}
    is_chemistry = data.learning_settings.get('class_based') and (data.curriculum or {}).get('id') == 'chemistry-2025'
    tree_builder = chemistry_tree_builder(config.workbook) if is_chemistry else math_tree_files
    tree_link = ('chemistree.html', 'Chemistree') if is_chemistry else ('mathtree.html', 'Mathtree')
    if (data.curriculum or {}).get('id') == 'custom-course':
        tree_builder = course_tree_files
        tree_link = ('course-tree.html', 'Fagtre' if data.curriculum.get('language') == 'nb' else 'Course tree')
    student_paths = dashboard_filenames(data, config.output)
    for sid, filename in student_paths.items():
        path = Path(filename)
        tree = tree_builder(data, sid, path.name) if data.learning_settings.get('class_based') else {}
        assets.update({(path.parent / name).as_posix(): content for name, content in tree.items()})
        pages[filename] = render_student(data, sid, include_examples, state, tree_link=tree_link if tree else None, resource_base="resources/", completed_tickets=completed_tickets(config.workspace, sid))
    if fingerprints(config) != source_versions:
        raise WorkbookError('Inputs changed while rendering. Retry generation to make a consistent snapshot.')
    output = Path(config.output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / 'generation.json'
    try:
        previous = json.loads(manifest_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        previous = {}
    changed_files = []
    with TemporaryDirectory(prefix='.studentdash-', dir=output) as staging:
        for name, content in {**assets, **pages}.items():
            target = output / name
            if target.is_symlink() or not target.resolve().is_relative_to(output):
                raise WorkbookError('Export folder contains an unsafe linked file.')
            payload = content.encode('utf-8')
            if target.is_file() and target.read_bytes() == payload:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = Path(staging) / 'export'
            temporary.write_bytes(payload)
            temporary.replace(target)
            changed_files.append(name)
    # Only remove obsolete generated filenames inside the explicitly configured output.
    current_names = {name.casefold() for name in pages}
    for name in previous.get('pages', {}):
        if name == Path(name).name and name.endswith('.html') and name.casefold() not in current_names:
            (output / name).unlink(missing_ok=True)
    # Only public repository assets are copied, including shared learning-centre files.
    for asset in ([] if data.learning_settings.get('class_based') or data.learning_settings.get('metadata_only') else (ROOT / 'resources').rglob('*')):
        if asset.is_file() and asset.suffix in {'.html', '.css', '.js', '.json'}:
            target = output / 'resources' / asset.relative_to(ROOT / 'resources')
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(asset, target)
    manifest = {'generated_at': build_dashboard(data, next(iter(data.students)), False).generated_at,
                'class_id': data.learning_settings.get('class_id'),
                'workbook_sha256': source_versions['workbook'],
                'include_examples': include_examples, 'fingerprints': source_versions,
                'student_paths': {
                    **saved_dashboard_paths(output, data.learning_settings.get('class_id')),
                    **(student_paths if data.learning_settings.get('class_based') else {}),
                },
                'changed_files': sorted(changed_files),
                'pages': {name: hashlib.sha256(html.encode('utf-8')).hexdigest() for name, html in pages.items()}}
    with TemporaryDirectory(prefix='.studentdash-', dir=output) as staging:
        staged_manifest = Path(staging) / 'generation.json'
        staged_manifest.write_text(json.dumps(manifest), encoding='utf-8')
        staged_manifest.replace(manifest_path)
    return data, list(pages)
