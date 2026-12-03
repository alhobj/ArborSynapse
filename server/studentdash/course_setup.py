"""Create a classroom profile from teacher-reviewed syllabus metadata."""
import json
import re

from .curriculum import validate_curriculum, node_index
from .entry import EntryError

COURSE_SCHEMA = 'genarbor-course-v1'
IDENTIFIER = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}\Z')


def syllabus_prompt(subject, book, guidance, language):
    example = {
        'schema': COURSE_SCHEMA,
        'nodes': [{'id': 'topic-1', 'code': '1', 'title': 'Example topic', 'parent': None,
                   'prerequisites': [], 'reference': 'Syllabus p. 4', 'book_reference': ''}],
        'categories': [{'id': 'action_verbs', 'name': 'Action verbs', 'values': ['Explain']}],
        'action_verb_category': 'action_verbs',
    }
    name = 'Norwegian Bokmål' if language == 'nb' else 'English'
    instructions = (
        f'Create a course map for {subject} in {name} using the syllabus I attach. '
        'Return one JSON object only. Use the schema and field names below. '
        'Divide the syllabus into meaningful sections and assessable subtopics. Use concise titles and cite '
        'the syllabus section or page in reference. Preserve official codes where provided. '
        'Use stable unique IDs without spaces. Use parent for hierarchy and prerequisites only for clear learning dependencies. '
        'Do not invent objectives, references or dependencies. Leave unsupported reference fields empty. '
        'Propose clearly named question-classification categories from the syllabus, such as skills, action verbs, '
        'task context or methods where relevant. Give each category distinct values a teacher could apply to '
        'assessment questions. Name the action-verb category by ID, or use null if none applies. '
        'Use the textbook for chapter ordering or book_reference only when a contents page or other source is supplied. '
        'Keep syllabus references even when using book chapters. Do not infer textbook chapter numbers from its title. '
        'Do not include student names, scores, answers or personal data.'
    )
    if language == 'nb':
        instructions = (
            f'Lag et fagkart for {subject} på norsk bokmål (Norwegian Bokmål) basert på vedlagt læreplan. '
            'Svar med ett JSON-objekt. Behold feltnavnene i eksempelet. '
            'Del læreplanen inn i hovedemner og underemner som kan vurderes hver for seg. '
            'Bruk korte titler, behold offisielle koder og oppgi sidetall eller avsnitt i reference. '
            'Bruk unike, stabile ID-er uten mellomrom. Bruk parent for hierarki og prerequisites for tydelige forkunnskaper. '
            'Ikke finn på læreplanmål, referanser eller avhengigheter. La referansefeltene stå tomme når kilden mangler. '
            'Foreslå tydelige vurderingskategorier fra læreplanen, for eksempel ferdigheter, handlingsverb, '
            'oppgavekontekst eller metoder, med verdier læreren kan tilordne oppgaver. '
            'Oppgi ID-en til kategorien for handlingsverb i action_verb_category, eller null hvis den ikke passer. '
            'Bruk lærebokens kapittelinndeling eller book_reference bare når en innholdsfortegnelse eller annen kilde er vedlagt. '
            'Behold læreplanreferansene. Ikke utled kapittelnumre fra boktittelen. '
            'Ikke ta med elevnavn, poeng, fasit eller personopplysninger.'
        )
        instructions += (
            ' For LK20: Bruk kompetansemålene til å avgrense fagkartet og foreslå handlingsverb. '
            'Bruk Om faget til egne kategorier for kjerneelementer (core_elements), grunnleggende ferdigheter '
            '(basic_skills) og tverrfaglige temaer (cross_curricular_themes). Bruk betegnelsene fra det aktuelle '
            'faget, og utelat kategorier som mangler kilder. Bruk overordnet del og fagets sentrale verdier '
            'som tolkningsgrunnlag. Foreslå bare kategorier som kan brukes meningsfullt på oppgavenivå.'
        )
        example['nodes'][0].update(title='Eksempel på emne', reference='Læreplan, s. 4')
        example['categories'][0].update(name='Handlingsverb', values=['Forklar'])
    if language == 'nb':
        design = (
            'Bygg treet ut fra hva eleven skal kunne vise. La hvert underemne dekke én avgrenset, vurderbar '
            'kompetanse. Tilpass detaljnivået til trinnet, fagets plass i opplæringen og forkunnskaper som er '
            'oppgitt i kildene eller av læreren. Unngå en node for hvert fagord. Gi et begrep en egen node '
            'når forståelsen trengs for videre arbeid. Skill begrepet fra anvendelsen når de må læres og '
            'vurderes hver for seg. Bruk korte substantivfraser for begreper og konkrete verbfraser for '
            'ferdigheter, for eksempel «Vekstfaktor» og «Beregn vekstfaktor fra prosentvis endring». '
            'Samle fakta som må huskes, bare der de støtter videre læring. Ta med praktiske, muntlige '
            'og utforskende ferdigheter der læreplanen krever dem. Formuler titlene med egne ord.\n\n'
            'Gå over prerequisites en ekstra gang, også på tvers av hovedemner. Legg bare inn direkte '
            'forkunnskaper eleven trenger for å mestre noden, uavhengig av vanlig undervisningsrekkefølge. '
            'La listen stå tom der ingen sikker kobling finnes. Før du svarer, sjekk at alle ID-er er '
            'unike, at parent og prerequisites viser til noder i samme JSON, og at ingen av dem danner '
            'sirkler. Sjekk at de relevante kompetansemålene er dekket uten unødige duplikater.'
        )
    else:
        design = (
            'Build the tree around what learners can demonstrate. Give each subtopic one assessable focus. '
            'Choose the level of detail using the course stage and prior knowledge stated in the sources or '
            'by the teacher. Give a concept its own node when later work depends on understanding it. '
            'Separate the concept from its application when they need separate teaching and assessment. '
            'Use short noun phrases for concepts and concrete verb phrases for skills, such as “Growth factor” '
            'and “Calculate a growth factor from a percentage change”. Group recall facts only where they '
            'support later learning. Include practical, oral and investigative skills where the syllabus calls '
            'for them. Write titles in your own words.\n\n'
            'Review prerequisites again, including across topic groups. Include only direct learning '
            'dependencies and leave uncertain links empty. Before responding, check that IDs are unique, '
            'parent and prerequisites reference nodes in the same JSON, and neither creates cycles. '
            'Check coverage of the relevant learning objectives and remove duplicate nodes.'
        )
    instructions += '\n\n' + design
    inputs = {'subject': subject, 'textbook': book or None, 'teacher_guidance': guidance or None}
    return instructions + '\n\n' + json.dumps(inputs, ensure_ascii=False, indent=2) + '\n\n' + json.dumps(example, ensure_ascii=False, indent=2)


def _text(value, limit=250, required=False):
    if not isinstance(value, str) or len(value) > limit or required and not value.strip():
        raise EntryError('Check the required text fields and their lengths.')
    return value.strip()


def _id(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise EntryError('Use IDs of at most 64 letters, numbers, dots, dashes or underscores.')
    return value


def parse_course(raw, subject, book, language):
    raw = raw.strip()
    fenced = re.fullmatch(r'```(?:json)?\s*\n(.*?)\n```', raw, re.S | re.I)
    if fenced:
        raw = fenced[1]
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError) as error:
        raise EntryError('Paste the complete course JSON.') from error
    if not isinstance(value, dict) or value.get('schema') != COURSE_SCHEMA:
        raise EntryError('Use the course JSON format from the setup prompt.')
    rows = value.get('nodes')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 400:
        raise EntryError('Include between 1 and 400 syllabus topics.')
    nodes = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('prerequisites', []), list):
            raise EntryError('Each topic must have an ID, title and valid prerequisite list.')
        nodes.append(dict(id=_id(row.get('id')), label=_text(row.get('title'), required=True),
                          code=_text(row.get('code', ''), 60), parent=_id(row['parent']) if row.get('parent') is not None else None,
                          prerequisites=list(dict.fromkeys(_id(p) for p in row.get('prerequisites', []))),
                          reference=_text(row.get('reference', '')), book_reference=_text(row.get('book_reference', ''))))
    categories, options = {}, {}
    specs = value.get('categories', [])
    if not isinstance(specs, list) or len(specs) > 20:
        raise EntryError('Include up to 20 classification categories.')
    for spec in specs:
        if not isinstance(spec, dict) or not isinstance(spec.get('values'), list) or not 1 <= len(spec['values']) <= 100:
            raise EntryError('Each classification category needs a name and 1–100 values.')
        key = _id(spec.get('id'))
        if key in categories:
            raise EntryError('Classification category IDs must be unique.')
        categories[key] = list(dict.fromkeys(_text(v, 100, True) for v in spec['values']))
        options[key] = dict(label=_text(spec.get('name'), 100, True), multiple=True)
    command = value.get('action_verb_category')
    if command is not None and _id(command) not in categories:
        raise EntryError('The action-verb category must refer to a configured category.')
    curriculum = dict(schema=1, id='custom-course', version='1', label=_text(subject, 200, True),
                      language=language, textbook=_text(book), nodes=nodes)
    validate_curriculum(curriculum)
    return dict(name=curriculum['label'], curriculum=curriculum, categories=categories,
                category_options=options, command_category=command)


def course_nodes(curriculum):
    index = node_index(curriculum)
    children = {}
    for node in index.values():
        children.setdefault(node.get('parent'), []).append(node)
    def branch(node):
        return dict(node, children=[branch(child) for child in children.get(node['id'], [])])
    return [branch(node) for node in children.get(None, [])]


def editable_course(profile):
    curriculum = profile['curriculum']
    return dict(schema=COURSE_SCHEMA, nodes=[
        dict(id=n['id'], title=n['label'], code=n.get('code', ''), parent=n.get('parent'),
             prerequisites=n.get('prerequisites', []), reference=n.get('reference', ''),
             book_reference=n.get('book_reference', '')) for n in curriculum['nodes']],
        categories=[dict(id=key, name=profile.get('category_options', {}).get(key, {}).get('label', key),
                         values=values) for key, values in profile['categories'].items()],
        action_verb_category=profile.get('command_category'))


def check_course_update(doc, profile):
    """Keep historical evidence resolvable by stable topic and category IDs."""
    allowed = node_index(profile['curriculum'])
    learning = doc.get('learning', {})
    used = set(learning.get('covered_course_topics', [])) | set(learning.get('course_practice', {}))
    for assessment in doc['assessments']:
        for question in assessment['questions']:
            used.update(question.get('curriculum_nodes', []))
            for key, values in question.get('tags', {}).items():
                if set(values) - set(profile['categories'].get(key, [])):
                    raise EntryError('Assessment questions still use a removed classification. Reclassify them first.')
    if used - allowed.keys():
        raise EntryError('Assessment questions or coverage still use a removed topic. Clear those links first.')
