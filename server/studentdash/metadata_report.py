"""Learner-only reporting that needs marks and saved question metadata."""
from .classification import performance
from .curriculum import evidence_by_node


def evidence(data, sid):
    own = [r for r in data.question_results if r.student_id == sid]
    question_tags = {}
    for tag in data.question_tags:
        question_tags.setdefault(tag.question_id, set()).add((tag.category, tag.tag))
    groups = {}
    for category in data.learning_settings.get('report_categories', {}):
        values = list(dict.fromkeys(data.learning_settings['report_categories'][category]))
        rows = []
        for tag in values:
            result = performance(data, sid, [(category, tag)])
            count = len(result['question_ids'])
            rows.append(dict(label=tag, score=result['score'], maximum=result['maximum'], percent=result['percent'], count=count,
                ungraded=sum(r.status != 'graded' for r in own if (category, tag) in question_tags.get(r.question_id, ())),
                pattern=pattern(count, result['percent'])))
        rows.sort(key=lambda row: row['count'] == 0)
        groups[category] = dict(has_graded=any(row['count'] for row in rows), label=data.learning_settings.get('category_options', {}).get(category, {}).get('label', category), rows=rows, unknown=sum(not any(c == category for c, _ in question_tags.get(r.question_id, ())) for r in own))
    groups = dict(sorted(groups.items(), key=lambda item: not item[1]['has_graded']))
    syllabus = []
    for row in evidence_by_node(data, sid).values():
        percent = 100 * row['score'] / row['maximum'] if row['maximum'] else None
        syllabus.append(dict(row, percent=percent, pattern=pattern(row['count'], percent)))
    from .curriculum_tree import tree
    from .curriculum import node_index
    nodes = {row['node_id']: row for row in syllabus}
    allowed = node_index(data.curriculum or {})
    categories = data.learning_settings.get('category_options', {})
    questions = []
    entries = [(result, 'points', '') for result in own]
    entries.extend(entry for entry in data.qualitative_results.get(sid, ())
                   if entry[0].assessment_id in data.assessments)
    order = {qid: index for index, qid in enumerate(data.questions)}
    for result, mode, feedback in sorted(entries, key=lambda entry: order[entry[0].question_id]):
        question = data.questions[result.question_id]
        curriculum = []
        for key in data.question_curriculum.get(question.id, []):
            if key in allowed:
                node = allowed[key]
                code, label = node.get('code', ''), node['label']
                curriculum.append(label if not code or label == code or label.startswith(code + ' ')
                                  else f'{code} · {label}')
        if not curriculum and question.topic:
            curriculum.append(question.topic)
        tags = {}
        for category, tag in sorted(question_tags.get(question.id, ())):
            tags.setdefault(category, []).append(tag)
        tagged_values = {tag for values in tags.values() for tag in values}
        verbs = [verb.strip() for verb in question.action_verb.split(',') if verb.strip()] if question.action_verb else []
        questions.append(dict(assessment_id=result.assessment_id, assessment=data.assessments[result.assessment_id].name,
            number=question.number, text=question.text, score=result.score, maximum=question.marks,
            status='recorded' if feedback else result.status, mode=mode, feedback=feedback, scope=question.level, curriculum=curriculum,
            classifications=[(categories.get(category, {}).get('label', category), values)
                             for category, values in tags.items()],
            action_verb=', '.join(verb for verb in verbs if verb not in tagged_values)))
    unclassified = [r for r in own if not any(n in allowed for n in data.question_curriculum.get(r.question_id, []))]
    graded = [r for r in unclassified if r.status == 'graded']
    unknown = dict(count=len(graded), ungraded=len(unclassified)-len(graded),
                   score=sum(r.score for r in graded), maximum=sum(data.questions[r.question_id].marks for r in graded))
    unknown['percent'] = 100 * unknown['score'] / unknown['maximum'] if unknown['maximum'] else None
    return dict(groups=groups, syllabus=syllabus, questions=questions,
                curriculum_tree=tree(data.curriculum, nodes), unclassified=unknown)


def pattern(count, percent):
    if count < 2 or percent is None:
        return 'Insufficient evidence'
    return 'Strength' if percent >= 75 else ('Low performance' if percent < 50 else 'Developing')
