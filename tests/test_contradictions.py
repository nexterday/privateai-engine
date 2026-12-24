# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the search for contradictions."""

import unittest

from engine.errors import Refused
from engine.tasks.find_contradictions import values
from engine.tasks.values import apart, differ, find
from .case import TaskCase


def slots(*rows):
    """An answer of the model."""
    return {str(i): {'thing': thing, 'meaning': meaning} for i, (thing, meaning) in enumerate(rows, 1)}


class ValuesTest(unittest.TestCase):
    def test_find(self):
        june = frozenset((12, 6))
        for written, kind, worth in (
            ('12 June 2026', 'date', (june, 2026)), ('June 12, 2026', 'date', (june, 2026)), ('12. Juni', 'date', (june, 0)),
            ('12 juin', 'date', (june, 0)), ('12 giugno 2026', 'date', (june, 2026)), ('12 de junio de 2026', 'date', (june, 2026)),
            ('2026-06-12', 'date', (june, 2026)), ('12.6.26', 'date', (june, 2026)), ('6/12/2026', 'date', (june, 2026)),
            ('1er mars', 'date', (frozenset((1, 3)), 0)), ('18:00', 'time', 1080), ('6 pm', 'time', 1080), ('12 am', 'time', 0),
            ('9h30', 'time', 570),
            ('9 Uhr', 'time', 540), ('9.30 Uhr', 'time', 570), ('40 %', 'share', 40), ('12,5 Prozent', 'share', 12.5),
            ('90 minutes', 'duration', 90),
            ('1.5 hours', 'duration', 90), ('2 Wochen', 'duration', 20160), ('zwei', 'count', 2), ('twice', 'count', 2),
            ('2500', 'count', 2500),
        ):
            self.assertEqual([(kind, written, worth)], find(f'It is {written} here'), written)
        self.assertEqual([], find('The report is due soon. We set the date in May. Il mare. Die Sonde.'))
        self.assertEqual([], find('45/99/'))
        self.assertEqual([], find('Quiz 1, week 3 and Kapitel 4'))
        self.assertEqual(['two'], [value[1] for value in find('Take quiz two')])

    def test_differ(self):
        one, other = (find(text)[0][2] for text in ('12 June', '12.06.2026'))
        self.assertFalse(differ('date', one, other))
        self.assertTrue(differ('date', find('12 June 2025')[0][2], other))
        self.assertFalse(differ('time', find('6 pm')[0][2], find('18:00')[0][2]))


    def test_apart(self):
        first = lambda sentence: values([{'text': sentence}])[0]
        for one, two, expected in (
            ('150 to 250 words', '200 words', False), ('between 150 and 250 words', '300 words', True), ('150-250 words', '250 words', False),
            ('zwischen 10 und 20 Prozent', '30 %', False), ('at least 150 words', 'at most 250 words', False),
            ('mindestens 300 Wörter', 'höchstens 250 Wörter', True), ('at most 250 words', 'at most 300 words', True),
            ('up to three attempts', '2 attempts', True), ('2 to 3 hours', '4 hours', False), ('2 hours', '3 hours', True),
            ('12 June to 14 June', '14.06.', False), ('12 June to 14 June', '15 June', True),
        ):
            self.assertEqual(expected, apart(first(one), first(two)), (one, two))
        self.assertEqual(['3 hours'], [value['value'] for value in values([{'text': 'It takes 2 to 3 hours.'}])])


class FindContradictionsTest(TaskCase):
    FACTS = [{'thing': 'Report', 'meaning': 'deadline', 'value': '2026-06-12'},
             {'thing': 'Quiz 1', 'meaning': 'attempts allowed', 'value': '1'},
             {'thing': 'Quiz 2', 'meaning': 'attempts allowed', 'value': '2'}]

    def test_contradictions(self):
        texts = [{'name': 'Welcome', 'text': 'Hello. The report is due on 19 June 2026. It counts 40 %.\nYou can try each quiz twice.'},
                 {'name': 'Week 5', 'text': 'Hand in your reports by 12. Juni. Bring boots.'}]
        result, asked = self.go('find_contradictions', {'facts': self.FACTS, 'texts': texts}, slots(
            ('the report', 'deadline'), ('report', 'share of the grade'), ('quiz', 'attempts allowed'), ('reports', 'deadline')))
        self.assertIn('1. Welcome: The report is due on >>19 June 2026<<. [deadline / day of the event / beginning / other]',
                      asked[0]['messages'][0]['content'])
        self.assertIn('Report, Quiz 1, Quiz 2', asked[0]['messages'][0]['content'])
        self.assertEqual(['1', '2', '3', '4'], asked[0]['schema']['required'])
        june, first, last = ({'text': 1, 'quote': 'The report is due on 19 June 2026.', 'value': '19 June 2026'},
                                {'fact': 1, 'value': '2026-06-12'},
                             {'text': 2, 'quote': 'Hand in your reports by 12. Juni.', 'value': '12. Juni'})
        self.assertEqual({'values': 4, 'cut': False, 'contradictions': [
            {'about': 'Report', 'meaning': 'deadline', 'first': first, 'second': june},
            {'about': 'Quiz 1', 'meaning': 'attempts allowed', 'first': {'fact': 2, 'value': '1'},
             'second': {'text': 1, 'quote': 'You can try each quiz twice.', 'value': 'twice'}},
            {'about': 'the report', 'meaning': 'deadline', 'first': june, 'second': last},
        ]}, result)

    def test_answers_that_do_not_fit(self):
        texts = [{'name': 'A', 'text': 'The essay is due on 3 May. The exam is on 4 May.'}]
        for answer in ({}, slots(('essay', 'deadline'), ('essay', 'deadline')),
                       slots(('essay', 'invented'), ('exam', 7)), {'1': 5, '2': None}):
            self.assertEqual([], self.go('find_contradictions', {'texts': texts}, answer)[0]['contradictions'])
        with self.assertRaises(Refused):
            self.go('find_contradictions', {'texts': texts}, 'no')

    def test_many_values(self):
        texts = [{'name': 'A', 'text': '\n'.join(f'Write {i} words.' for i in range(1, 401))}]
        result, asked = self.go('find_contradictions', {'texts': texts}, *[{}] * 12)
        self.assertEqual((12, True, 192), (len(asked), result['cut'], result['values']))

    def test_nothing_to_ask(self):
        nothing = {'contradictions': [], 'values': 0, 'cut': False}
        self.assertEqual(nothing, self.go('find_contradictions', {'texts': [{'name': 'A', 'text': ''}]})[0])
        for fact in ({'meaning': 'deadline', 'value': 'soon'}, {'meaning': 'deadline', 'value': '40 %'},
                     {'meaning': 'colour', 'value': '3'}):
            with self.assertRaises(Refused):
                self.go('find_contradictions', {'facts': [{'thing': 'A', **fact}], 'texts': [{'name': 'A', 'text': ''}]})


if __name__ == '__main__':
    unittest.main()

    def test_same_rule(self):
        texts = [{'name': 'Report', 'text': 'Write 150 to 250 words. Hand it in by 2 January.'},
                 {'name': 'Welcome', 'text': 'The report has at least 150 and at most 250 words. It is due on 9 January.'},
                 {'name': 'Forum', 'text': 'The report has at most 250 words.'}]
        length, due = ('report', 'length of the text'), ('report', 'deadline')
        result = self.go('find_contradictions', {'texts': texts}, slots(length, length, due, length, length, due, length))[0]
        self.assertEqual([('2 January', '9 January')],
                         [(found['first']['value'], found['second']['value']) for found in result['contradictions']])
