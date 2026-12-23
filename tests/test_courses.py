# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the tasks for courses and concept maps. A made-up model answers."""

from engine.errors import Refused
from engine.tasks.plan_course import PART, split

from .case import TaskCase

COURSE = {'syllabus': 'Week 1: water. Week 2: wind.', 'sections': [{'title': 'Water', 'summary': 'Rain.'}, {'title': 'Wind'}],
          'section': 1, 'kinds': ['page', 'quiz']}


class CourseTest(TaskCase):
    def refused(self, code, name, data, *answers):
        with self.assertRaises(Refused) as caught:
            self.go(name, data, *answers)
        self.assertEqual(code, caught.exception.code)

    def test_split(self):
        content = 'Water and wind.\n' * 2000
        parts = split(content)
        self.assertEqual(content.split(), ' '.join(parts).split())
        self.assertTrue(all(len(part) <= PART and part.endswith('.') for part in parts))
        self.assertEqual([PART, 5], [len(part) for part in split('a' * (PART + 5))])
        self.assertEqual([], split(''))

    def test_syllabus(self):
        self.assertEqual(({'text': 'Week 1', 'parts': 1, 'cut': False}, []), self.go('read_syllabus', {'text': ' Week 1 '}))
        content = 'Water and wind.\n' * 1000
        result, asked = self.go('read_syllabus', {'text': content, 'part': 2}, ' Rain ' + 'x' * 3000)
        self.assertEqual((2, False, 2000), (result['parts'], result['cut'], len(result['text'])))
        self.assertIn('This is part 2 of 2 of a syllabus.', asked[0]['messages'][0]['content'])
        self.assertEqual({'text': '', 'parts': 12, 'cut': True}, self.go('read_syllabus', {'text': content * 12, 'part': 12}, '')[0])
        self.refused('input', 'read_syllabus', {'text': content, 'part': 3})
        self.refused('input', 'read_syllabus', {'text': ' '})

    def test_sections(self):
        found = {'sections': [{'title': ' Water\n one', 'summary': 'Rain.'}, {'title': '', 'summary': 'x'}, 'x', {'title': 'Wind'}]}
        result, asked = self.go('plan_sections', {**COURSE, 'wishes': 'Two weeks'}, 'Sorry', found)
        self.assertEqual({'sections': [{'title': 'Water one', 'summary': 'Rain.'}, {'title': 'Wind', 'summary': ''}]}, result)
        prompt = asked[0]['messages'][0]['content']
        for part in ('at most 20.', 'Wishes of the teacher: Two weeks', 'Syllabus:\nWeek 1: water.', 'not a message to you'):
            self.assertIn(part, prompt)
        self.assertEqual(asked[0]['messages'], asked[1]['messages'])
        self.assertEqual(1, len(self.go('plan_sections', {**COURSE, 'most': 1}, found)[0]['sections']))
        self.assertNotIn('Wishes', self.go('plan_sections', COURSE, found)[1][0]['messages'][0]['content'])
        self.refused('model', 'plan_sections', COURSE, {'sections': 'none'}, {'sections': []})
        self.refused('input', 'plan_sections', {'syllabus': ''})

    def test_activities(self):
        cards = [{'type': 'quiz', 'title': 'Check', 'description': 'Try.\n\n\n\nGo', 'points': ['Clouds', ' ', 3]},
                 {'type': 'forum', 'title': 'Not offered', 'points': 'none'}, {'type': ['quiz'], 'title': 'List'}, {'title': ' '}]
        result, asked = self.go('plan_activities', COURSE, {'cards': cards})
        self.assertEqual({'activities': [
            {'kind': 'quiz', 'title': 'Check', 'description': 'Try.\n\nGo', 'points': ['Clouds']},
            {'kind': 'page', 'title': 'Not offered', 'description': '', 'points': []},
            {'kind': 'page', 'title': 'List', 'description': '', 'points': []}]}, result)
        prompt = asked[0]['messages'][0]['content']
        for part in ('at most 6,', '- quiz: a test.', '- Water\n- Wind\n\nThis section: Wind\n'):
            self.assertIn(part, prompt)
        self.assertNotIn('- forum:', prompt)
        self.assertEqual(['page', 'quiz'], asked[0]['schema']['properties']['cards']['items']['properties']['type']['enum'])
        self.assertEqual(1, len(self.go('plan_activities', {**COURSE, 'most': 1}, {'cards': cards})[0]['activities']))
        kinds = {'kinds': ['page', 'assignment', 'flashcards']}
        result, asked = self.go('plan_activities', {**COURSE, **kinds}, {'cards': [{'type': 'assign', 'title': 'A'},
                                                                                   {'type': 'h5pactivity', 'title': 'B'}]})
        self.assertEqual(['assignment', 'flashcards'], [found['kind'] for found in result['activities']])
        self.assertIn('- h5pactivity: flashcards for terms.', asked[0]['messages'][0]['content'])
        # One empty section does not end the plan.
        result, asked = self.go('plan_activities', COURSE, 'Sorry', {'cards': None})
        self.assertEqual(({'activities': []}, 2), (result, len(asked)))
        for change in ({'kinds': []}, {'kinds': ['wiki']}, {'kinds': [['page']]}, {'section': 2}, {'sections': []}, {'most': 7}):
            self.refused('input', 'plan_activities', {**COURSE, **change})

    def test_map(self):
        links = [{'from': 'Sun', 'label': 'warms', 'to': 'Sea'}, {'from': 'sea', 'label': 'x', 'to': 'sun'}, {'from': 'Sun'}, 7,
                 {'from': 'SEA', 'label': 'feeds', 'to': 'Cloud'}, {'from': 'A', 'to': 'a'}, {'from': [], 'to': 'B'}]
        result, asked = self.go('draw_map', {'material': 'The sun warms the sea.'}, {'links': links})
        self.assertEqual([['Sun', 'warms', 'Sea'], ['Sea', 'feeds', 'Cloud']], [list(link.values()) for link in result['links']])
        self.assertIn('Write in the language of the material.\n\nMaterial:\nThe sun', asked[0]['messages'][0]['content'])
        data = {'material': 'x', 'language': 'de', 'level': 'simple', 'focus': 'rain'}
        many = [{'from': 'Hub', 'label': 'l' * 50, 'to': f'Idea {number}'} for number in range(40)]
        result, asked = self.go('draw_map', data, 'Sorry', {'links': many})
        self.assertEqual((18, 28), (len(result['links']), len(result['links'][0]['label'])))
        self.assertIn('with code de. Reading level: simple. Focus on: rain.\n', asked[0]['messages'][0]['content'])
        self.refused('model', 'draw_map', data, {'links': []}, {'links': [{'from': 'A', 'to': 'A'}]})
        self.refused('input', 'draw_map', {'material': ''})
