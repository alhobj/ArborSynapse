import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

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
            self.assertIn('Sett opp et fag', client.get('/setup').text)
            self.assertIn('Set up a course', client.get('/setup?language=en').text)
            self.assertIn('Set up a course', client.get('/setup').text)
            self.assertIn('Sett opp et fag', client.get('/setup?language=nb').text)
            with client.session_transaction() as session:
                csrf = session['csrf_token']
            fields = dict(csrf_token=csrf, language='nb', subject='Historie',
                          grade_scale='6', book='Lærebok i historie', name='Historie demo', roster='Elev A\nElev B')
            prompt = client.post('/setup', data=dict(fields, action='prompt')).text
            self.assertIn('Lag et fagkart for Historie på norsk bokmål', prompt)
            self.assertNotIn('Elev A', prompt)
            self.assertIn('Eksempel på emne', prompt)
            self.assertIn('Læreplan, s. 4', prompt)
            raw = dict(schema='genarbor-course-v1',
                       nodes=[dict(id='sources', title='Kilder'),
                              dict(id='critical', parent='sources', title='Kildekritikk', code='K1.1')],
                       categories=[dict(id='verb', name='Handlingsverb', values=['Drøft']),
                                   dict(id='skills', name='Ferdigheter', values=['Vurdere kilder'])],
                       action_verb_category='verb')
            invalid = dict(raw, nodes=[dict(id='cycle', title='Cycle', parent='cycle')])
            self.assertEqual(client.post('/setup', data=dict(fields, action='review', raw=json.dumps(invalid))).status_code, 400)
            preview = client.post('/setup', data=dict(fields, action='review', raw=json.dumps(raw)))
            self.assertIn('Ferdigheter', preview.text)
            created = client.post('/setup', data=dict(fields, action='create', raw=json.dumps(raw)))
            self.assertEqual(created.status_code, 303)
            key = created.location.rsplit('/', 1)[-1]
            self.assertIn('Kildekritikk', client.get(created.location + '/course-tree').text)
            self.assertIn('Importer vurdering', client.get(created.location).text)
            store = ClassStore(folder / 'entered_classes')
            doc = store.read(key)
            self.assertEqual(doc['profile']['grade_scale'], 6)
            sids = [student['id'] for student in doc['students']]
            aid = save_assessment(store, key, None, dict(
                name='Kildeprøve', date='2026-12-01', participants=sids,
                questions=[dict(number='1', marks=3, text='Drøft kilden',
                                tags={'verb': ['Drøft'], 'skills': ['Vurdere kilder']},
                                curriculum_nodes=['critical']),
                           dict(number='2', mode='level', curriculum_nodes=['critical']),
                           dict(number='3', mode='text')]), doc['version'])
            save_scores(store, key, aid, [['2', 'Høy', 'God kildekritikk'], ['0', 'Lav', 'Øv på begrunnelser']], store.read(key)['version'])
            scores = client.get(f'{created.location}/assessments/{aid}/scores')
            self.assertEqual(scores.status_code, 200)
            self.assertIn('Lagre resultater', scores.text)
            self.assertIn('value="Høy"', scores.text)
            saved = client.post(created.location + '/course-tree', data={
                'csrf_token': csrf, 'version': store.read(key)['version'], 'covered': 'critical'})
            self.assertEqual(saved.status_code, 303)
            settings = created.location + '/course-settings'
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
            copied = client.post(settings, data=dict(csrf_token=csrf, action='reuse', name='Historie neste år', roster='Elev C'))
            self.assertEqual(copied.status_code, 303)
            cloned = store.read(copied.location.rsplit('/', 1)[-1])
            self.assertEqual(cloned['assessments'], [])
            self.assertEqual(cloned['profile']['grade_scale'], 6)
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
            report = next(trees[0].parent.glob('Elev A*.html')).read_text(encoding='utf-8')
            self.assertIn('God kildekritikk', report)
            self.assertIn('Høy', report)
            other = next(trees[1].parent.glob('Elev B*.html')).read_text(encoding='utf-8')
            self.assertNotIn('God kildekritikk', other)
            self.assertIn('Ferdigheter', report)
            self.assertIn('Vurderingshistorikk', report)
            self.assertIn('Grafisk fagkart', trees[0].read_text(encoding='utf-8'))
            self.assertIn('Kildekritikk og tolkning', report)
            self.assertIn('Forslag til karakter 5', report)
            path = created.location + '/import'
            self.assertIn('Lag vurderingsmetadata', client.get(path).text)
            metadata = dict(schema=SCHEMA, class_id=key, name='Muntlig vurdering',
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
