# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the tasks for exams on paper."""

import json

from engine.errors import Refused
from engine.tasks import TASKS, run
from engine.tasks.read_page import check_digit, doubtful
from .case import Signer, TaskCase


class PagesTest(TaskCase):
    @staticmethod
    def read(*answers, images=1):
        body, asked = {'input': {}, 'images': images}, []
        for answer in [*answers, None]:
            found = run(TASKS['read_page'], body, Signer)[1]
            if 'result' in found:
                return found['result'], asked
            asked.append(found['ask'])
            body = {'state': found['state'], 'answer': answer if isinstance(answer, str) else json.dumps(answer)}
        raise AssertionError('The task asks for another answer')

    def test_read_page(self):
        code = f'012-3-{check_digit(12, 3)}'
        lines = [{'text': 'v = 2 g h', 'crossed_out': True}, {'text': ' ', 'crossed_out': False}, {'text': 'v = 20 m/s²'}, 'x']
        result, asked = self.read('no', {'code': f'No {code}', 'lines': lines}, '```\nv=2gh\nv = 26 m/s^2\n```')
        self.assertEqual({'sheet': {'booklet': 12, 'page': 3}, 'second': '', 'lines': [
            {'text': 'v = 2 g h', 'crossed': True, 'doubtful': []},
            {'text': 'v = 20 m/s²', 'crossed': False, 'doubtful': [[4, 6]]}]}, result)
        self.assertEqual([[1]] * 3, [ask['messages'][0]['images'] for ask in asked])
        wrong = f'012-3-{(check_digit(12, 3) + 1) % 10}'
        self.assertIsNone(self.read({'code': wrong, 'lines': []}, '-')[0]['sheet'])
        result = self.read({'code': '', 'lines': []}, 'Hello')[0]
        self.assertEqual([[], 'Hello', None], [result['lines'], result['second'], result['sheet']])
        with self.assertRaises(Refused):
            self.read('no', {'lines': 'x'})
        with self.assertRaises(Refused):
            self.read(images=0)

    def test_check_digit(self):
        # 1203: 3 * 3 + 0 + 2 * 3 + 1 = 16.
        self.assertEqual([4, 4, 7], [check_digit(12, 3), check_digit(1, 1), check_digit(987, 12)])
        # One wrong digit is always noticed.
        self.assertTrue(all(check_digit(123, 4) != check_digit(other, 4) for other in (113, 124, 923, 120)))

    def test_doubtful(self):
        self.assertEqual([[4, 7]], doubtful('The cat sat', 'The hat sat'))
        self.assertEqual([[8, 11]], doubtful('The cat sat', 'The cat sat down'))
        self.assertEqual([[0, 3], [4, 7]], doubtful('The cat', ''))
        self.assertEqual([], doubtful('', 'The cat'))
        self.assertEqual([], doubtful('H₂O → x²·2', 'H2O → x^2 × 2'))

    def test_sort_pages(self):
        def place(booklet, page):
            return {'booklet': booklet, 'page': page}
        result, asked = self.go('sort_pages', {'length': 3, 'booklets': [1, 2, 3, 4], 'pages': [
            place(1, 1), None, place(1, 3), place(2, 1), place(2, 1), None, None, place(3, 3), place(9, 1), place(3, 1)]})
        self.assertEqual([(1, 1, 'sure'), (1, 2, 'guess'), (1, 3, 'sure'), (2, 1, 'double'), (2, 1, 'double'), (2, 2, 'guess'),
                          (0, 0, 'unknown'), (3, 3, 'sure'), (0, 0, 'unknown'), (3, 1, 'sure')],
                         [(page['booklet'], page['page'], page['state']) for page in result['pages']])
        self.assertEqual([{'booklet': 1, 'pages': [2]}, {'booklet': 2, 'pages': [2, 3]}, {'booklet': 3, 'pages': [2]}], result['missing'])
        self.assertEqual(([4], []), (result['unused'], asked))
        for data in ({'length': 0}, {'length': 2, 'booklets': ['1']}, {'length': 2, 'pages': [1]}, {'length': 2, 'pages': 'x'}):
            with self.assertRaises(Refused):
                self.go('sort_pages', data)
