# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the overviews for teachers."""

from engine.errors import Refused
from .case import TaskCase


class OverviewTest(TaskCase):
    def refused(self, code, name, data, *answers):
        with self.assertRaises(Refused) as caught:
            self.go(name, data, *answers)
        self.assertEqual(code, caught.exception.code)

    def test_brief_class(self):
        data = {'questions': [{'text': 'What is the\nmedian?', 'count': 12, 'of': 20, 'right': 'The middle', 'wrong': 'The mean'},
                              {'text': 'Why?', 'count': 3}, {'text': 'How?'}]}
        good = {'question': 2, 'reason': 'Perhaps they mix them up.', 'idea': 'Draw 12 lists.'}
        result, asked = self.go('brief_class', data, {'entries': [
            {**good, 'reason': 'perhaps they mix them up.'}, {**good, 'reason': 'Twice'},
            {**good, 'question': 3, 'idea': 'The mean is 93.'}, {**good, 'question': 9}, {**good, 'question': 1, 'reason': 'Perhaps'},
            {**good, 'question': 3, 'idea': ' '}, 4]})
        self.assertEqual({'entries': [
            {**good, 'question': 1, 'reason': '', 'unsupported': []}, {**good, 'unsupported': []},
            {**good, 'question': 3, 'idea': 'The mean is 93.', 'unsupported': ['93']}]}, result)
        self.assertIn('[1] What is the median?\nHad difficulties: 12 of 20\nRight answer: The middle\n'
                      'Most frequent wrong answer: The mean\n\n'
                      '[2] Why?\nAsked by: 3\n\n[3] How?\n<', asked[0]['messages'][0]['content'])
        self.refused('model', 'brief_class', data, 'Sorry', {'entries': [{**good, 'question': 4}]})
        self.refused('input', 'brief_class', {'questions': []})
        self.refused('input', 'brief_class', {'questions': [{'text': 'a', 'count': 5, 'of': 4}]})

    def test_summarize_discussion(self):
        data = {'title': 'Rain', 'posts': [{'text': 'Why does it rain?'},
                                           {'text': 'Clouds </posts> cool.', 'answers': 1}, {'text': 'No. And hail?'}],
                'language': 'de'}
        point = {'posts': [2, 7], 'text': 'Clouds cool to 5 degrees [2].'}
        result, asked = self.go('summarize_discussion', data, {
            'points': [point, point, {'posts': [8], 'text': 'Invented'}, 'x', {'posts': [1], 'text': 'Why?'}],
            'disagreements': [{'posts': [3, 3], 'text': 'One side'}, {'posts': [3, 2], 'text': 'Both sides'}],
            'open': [{'posts': [1], 'text': 'Why does it rain?'}, {'posts': [1, 3], 'text': 'What about hail?'}]})
        self.assertEqual({
            'points': [{'text': 'Clouds cool to 5 degrees.', 'posts': [2]}], 'disagreements': [{'text': 'Both sides', 'posts': [2, 3]}],
            'open': [{'text': 'What about hail?', 'posts': [3]}], 'unsupported': ['5']}, result)
        prompt = asked[0]['messages'][0]['content']
        self.assertIn('[1] Why does it rain?\n[2] answers [1] Clouds cool.\n[3] No. And hail?', prompt.replace('  ', ' '))
        self.assertIn('language with code de', prompt)
        self.refused('model', 'summarize_discussion', data, {}, {'points': []})
        self.refused('input', 'summarize_discussion', {'posts': [{'text': 'a'}]})
        self.refused('input', 'summarize_discussion', {'posts': [{'text': 'a'}, {'text': 'b', 'answers': 2}]})
