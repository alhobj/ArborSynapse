import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from server.studentdash.metadata_assessment import SCHEMA
from server.studentdash.config import Config
from server.studentdash.entry import ClassStore, save_assessment, save_scores
from server.studentdash.teacher import create_app


class CourseSetupTest(unittest.TestCase):
    def test_setup_review_and_private_exports(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            app = create_app(Config(folder / 'unused.xlsx', folder / 'exports'))
            app.testing = True
            client = app.test_client()
            csv_data = 'id,type,topic,name,description,depends_on,aids,instruction\ncritical,skill,Kilder,Kildekritikk,Kritisk vurdering,,,\n'
            catalog_data = json.dumps({'trees': [{'slug': 'no-vgs-history', 'title': 'Historie', 'division': 'vg2'}]})
            from server.studentdash.aiskilltrees import catalogue
            self.addCleanup(catalogue.cache_clear)
            with patch('server.studentdash.aiskilltrees.download',
                       side_effect=lambda path: catalog_data if path == 'catalog.json' else csv_data):
                self.assertIn('Historie', client.get('/setup').text)
                with client.session_transaction() as session:
                    csrf = session['csrf_token']
                fields = dict(csrf_token=csrf, tree='no-vgs-history', grade_scale='6',
                              name='Historie demo', roster='Elev A\nElev B')
                self.assertEqual(client.post('/setup', data=dict(fields, tree='outside')).status_code, 400)
                imported_tree = client.post('/setup', data=fields)
                self.assertEqual(imported_tree.status_code, 303)
                from urllib.parse import parse_qs, urlsplit
                target = parse_qs(urlsplit(imported_tree.location).query)
                self.assertEqual(target['section'], ['home'])
                key = target['class_key'][0]
                self.assertEqual(client.get(imported_tree.location).status_code, 200)
                self.assertIn('Kritisk vurdering', client.get(f'/classes/{key}/course-tree').text)
            raw = dict(schema='genarbor-course-v1',
                       nodes=[dict(id='sources', title='Kilder'),
                              dict(id='critical', parent='sources', title='Kildekritikk', code='K1.1')],
                       categories=[dict(id='verb', name='Handlingsverb', values=['Drøft']),
                                   dict(id='skills', name='Ferdigheter', values=['Vurdere kilder'])],
                       action_verb_category='verb')
            from server.studentdash.course_setup import parse_course
            store = ClassStore(folder / 'entered_classes')
            profile = parse_course(json.dumps(raw), 'Historie', '', 'nb')
            profile['grade_scale'] = 6
            doc = store.create('Historie demo', fields['roster'], profile)
            key = doc['id']
            class_url = '/classes/' + key
            sids = [student['id'] for student in doc['students']]
            aid = save_assessment(store, key, None, dict(
                name='Kildeprøve', assessment_type='Kildeverksted', date='2026-12-01', participants=sids,
                questions=[dict(number='1', marks=3, text='Drøft kilden',
                                tags={'verb': ['Drøft'], 'skills': ['Vurdere kilder']},
                                curriculum_nodes=['critical']),
                           dict(number='2', mode='level', curriculum_nodes=['critical']),
                           dict(number='3', mode='text')]), doc['version'])
            save_scores(store, key, aid, [['2', 'H', 'God kildekritikk'], ['0', 'l', 'Øv på begrunnelser']], store.read(key)['version'])
            scores = client.get(f'{class_url}/assessments/{aid}/scores')
            self.assertEqual(scores.status_code, 200)
            self.assertIn('Lagre resultater', scores.text)
            self.assertIn('value="Høy"', scores.text)
            teacher_tree = client.get(class_url + '/course-tree').text
            self.assertIn('Vis elevresultater', teacher_tree)
            class_marks = json.loads(re.search(r'const evidence = new Map\(Object.entries\((.*)\)\);', teacher_tree)[1])
            for node in ('sources', 'critical'):
                self.assertEqual([class_marks[node][k] for k in ('score', 'maximum', 'count')], [2, 6, 2])
            saved = client.post(class_url + '/course-tree', data={
                'csrf_token': csrf, 'version': store.read(key)['version'], 'covered': 'critical'})
            self.assertEqual(saved.status_code, 303)
            settings = class_url + '/course-settings'
            self.assertIn('Karakterskala', client.get(settings).text)
            version = store.read(key)['version']
            removed = dict(raw, nodes=[dict(id='sources', title='Kilder')])
            blocked = client.post(settings, data=dict(csrf_token=csrf, version=version,
                                                       raw=json.dumps(removed), grade_scale='6'))
            self.assertEqual(blocked.status_code, 400)
            self.assertIn('Et fjernet emne', blocked.text)
            raw['nodes'][1]['title'] = 'Kildekritikk og tolkning'
            configured = client.post(settings, data=dict(csrf_token=csrf, version=version,
                raw=json.dumps(raw), grade_scale='6', grade_boundaries='0 20 35 50 65 80'))
            self.assertEqual(configured.status_code, 303)
            self.assertEqual(store.read(key)['profile']['grade_scale'], 6)
            generated = client.post('/generate?class_key=' + key, data={'csrf_token': csrf})
            self.assertEqual(generated.status_code, 303)
            trees = sorted((folder / 'exports').rglob('course-tree.html'))
            self.assertEqual(len(trees), 2)
            self.assertIn('Gjennomgått i timen', trees[0].read_text(encoding='utf-8'))
            for path, expected in zip(trees, (2, 0)):
                html = path.read_text(encoding='utf-8')
                scores = json.loads(re.search(r'const evidence = new Map\(Object.entries\((.*)\)\);', html)[1])
                self.assertEqual(scores['critical']['score'], expected)
                self.assertEqual(scores['critical']['maximum'], 3)
                self.assertIn('Vurderingsrapport', html)
                self.assertNotIn('id="class-marks"', html)
            report = next(trees[0].parent.glob('Elev A*.html')).read_text(encoding='utf-8')
            self.assertIn('God kildekritikk', report)
            self.assertIn('Høy', report)
            self.assertIn('<option value="Kildeverksted">Kildeverksted</option>', report)
            self.assertIn('Start her', report)
            self.assertIn('class="topic-results"', report)
            self.assertIn('<th scope="col">Vurderte oppgaver</th>', report)
            self.assertIn('aria-label="Elevmeny"', report)
            self.assertIn('<time>2026-12-01</time> · <a href="#assessment-', report)
            self.assertEqual(client.get(class_url, query_string={'assessment_type': 'Kildeverksted'}).status_code, 200)
            other = next(trees[1].parent.glob('Elev B*.html')).read_text(encoding='utf-8')
            self.assertNotIn('God kildekritikk', other)
            self.assertIn('Ferdigheter', report)
            self.assertIn('Vurderingshistorikk', report)
            self.assertIn('Grafisk fagtre', trees[0].read_text(encoding='utf-8'))
            self.assertIn('Kildekritikk og tolkning', report)
            self.assertIn('Forslag til karakter 5', report)
            path = class_url + '/import'
            self.assertIn('Lag vurderingsmetadata', client.get(path).text)
            metadata = dict(schema=SCHEMA, class_id=key, name='Muntlig vurdering', assessment_type='Fagsamtale',
                            date='2026-12-02', questions=[dict(number='1', marks=None, mode='level')])
            draft = client.post(path, data=dict(csrf_token=csrf, method='metadata',
                version=store.read(key)['version'], chatgpt_response=json.dumps(metadata)))
            self.assertEqual(draft.status_code, 303)
            self.assertIn('Vurderingsform', client.get(draft.location).text)
            imported = client.post(draft.location, data=dict(csrf_token=csrf,
                version=store.read(key)['version'], payload=json.dumps(metadata)))
            self.assertEqual(imported.status_code, 303)
            self.assertIn('Lav / middels / høy', client.get(imported.location).text)
            before = store.read(key)
            self.assertIn('subject_dialogue', [a['assessment_type'] for a in before['assessments']])
            added = client.post(settings, data=dict(csrf_token=csrf, version=before['version'],
                                                    action='add_lk20', preset='mat09-02'))
            self.assertEqual(added.status_code, 303)
            after = store.read(key)
            self.assertEqual(after['assessments'], before['assessments'])
            self.assertEqual(after['profile']['grade_scale'], before['profile']['grade_scale'])
            self.assertEqual(after['profile']['categories']['verb'], ['Drøft'])
            self.assertEqual(len(after['profile']['categories']['core_elements']), 6)
            self.assertEqual(len(after['profile']['categories']['basic_skills']), 5)
            self.assertEqual(after['profile']['categories']['cross_curricular_themes'],
                             ['Demokrati og medborgerskap'])
            self.assertIn('Kjerneelementer', client.get(path).text)

    def test_lk20_presets_add_three_categories_without_overwriting(self):
        from server.studentdash.lk20_presets import PRESETS, add_classifications

        for preset in PRESETS:
            with self.subTest(preset=preset):
                existing = dict(id='basic_skills', name='Min kategori', values=['Min verdi'])
                course = dict(categories=[existing])
                add_classifications(course, preset)
                add_classifications(course, preset)
                self.assertEqual(course['categories'][0], existing)
                self.assertEqual(len(course['categories']), 3)
                self.assertTrue(all(item['values'] for item in course['categories']))
