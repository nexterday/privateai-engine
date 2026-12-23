# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the task that finds out why an answer was weak."""

from engine.errors import Refused
from .case import TaskCase

DATA = {'question': 'How long is it?', 'answer': 'I found nothing.',
        'passages': [{'name': 'Report', 'text': 'It has 1500 words. Hand it in.'}, {'name': 'Rain', 'text': 'Rain falls.'}]}
FOUND = {'needed': 'length', 'sentences': [1, 9]}


class ExplainTest(TaskCase):
    def cause(self, data, *answers):
        return self.go('explain_answer', data, *answers)[0]['cause']

    def test_causes(self):
        result, asked = self.go('explain_answer', DATA, FOUND, {'says': 'no answer'})
        self.assertEqual({'cause': 'overlooked', 'evidence': [{'source': 1, 'text': 'It has 1500 words.'}]}, result)
        # The model looks before it sees the answer, and compares with the found sentences only.
        first, second = (ask['messages'][0]['content'] for ask in asked)
        self.assertNotIn('I found nothing', first)
        self.assertIn('I found nothing', second)
        self.assertNotIn('Rain', second)
        self.assertEqual('none', self.cause(DATA, FOUND, {'says': 'same'}))
        self.assertEqual('overlooked', self.cause(DATA, FOUND, {'says': 'different'}))
        self.assertEqual('missing', self.cause(DATA, {**FOUND, 'sentences': []}))

    def test_without_model(self):
        self.assertEqual('missing', self.cause({**DATA, 'passages': []}))
        self.assertEqual('overlooked', self.cause({**DATA, 'answer': ''}, FOUND))

    def test_again(self):
        self.assertEqual('none', self.cause(DATA, 'Sorry', FOUND, {'says': 'maybe'}, {'says': 'same'}))
        for answers in ['x', 'x'], [FOUND, 'x', 'x']:
            with self.assertRaises(Refused) as caught:
                self.go('explain_answer', DATA, *answers)
            self.assertEqual('model', caught.exception.code)
