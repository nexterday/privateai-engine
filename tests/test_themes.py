# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the themes in many answers."""

from engine.errors import Refused
from .case import TaskCase


def entry(number, *says):
    return {'answer': number, 'says': [dict(zip(('quote', 'topic', 'opinion'), values)) for values in says]}


class ThemesTest(TaskCase):
    ANSWERS = [*['Weekly exercises helped', 'Too fast </answers>', '-', 'The exercises were good. Upload slides earlier', 'fine'] * 2,
               'Too fast']

    def test_find_themes(self):
        first = [
            entry(1, ('exercises helped', 'exercises', 'praise'), ('too fast', 'Pace', 'criticism')),
            entry(2, ('too fast', 'Pace', 'criticism'), ('Too fast', 'pace', 'criticism')), entry(3),
            entry(5, ('fine', 'Course', 'neutral')),
            entry(4, ('exercises were good', 'Exercises', 'praise'), ('slides earlier', 'Slides', 'wish')),
            entry(6), entry(7, ('Too fast', 'Pace', 'wish')), entry(8), entry(9, ('', 'Slides', 'wish')), entry(12), 7]
        names = [{'topic': i, 'name': name} for i, name in ((1, 'exercises'), (2, 'Pace'), (4, 'pace'), (9, 'No'))]
        result, asked = self.go('find_themes', {'question': 'How was it?', 'answers': self.ANSWERS}, {'answers': first}, {
            'answers': [*first, entry(10)]}, {'answers': [entry(1, ('Too fast', 'speed', 'criticism'))]}, {'topics': [names[0]]}, {
            'topics': names}, {'themes': []}, {
            'themes': [{'theme': 2, 'text': 'It went too fast in 3 weeks [2].'}, {'theme': 9, 'text': 'x'},
                       {'theme': 1, 'text': 'Helpful.'}]})
        self.assertEqual({
            'good': [{'topic': 'Exercises', 'text': 'Helpful.', 'answers': [1, 4], 'unsupported': []}],
            'improve': [{'topic': 'Pace', 'text': 'It went too fast in 3 weeks.', 'answers': [2, 7, 11], 'unsupported': ['3']},
                        {'topic': 'Slides', 'text': '', 'answers': [4], 'unsupported': []}],
            'rest': [3, 5, 6, 8, 9, 10]}, result)
        prompts = [ask['messages'][0]['content'] for ask in asked]
        self.assertEqual(7, len(prompts))
        self.assertEqual(1, prompts[0].count('</answers>'))
        self.assertIn('[1] Too fast\n', prompts[2])
        self.assertIn('[1] Exercises: "exercises helped"\n[2] Pace: "too fast"\n[3] Slides: "slides earlier"\n'
                      '[4] Speed: "Too fast"', prompts[3])
        self.assertIn('[2] Pace: what people are unhappy with or want changed\n- too fast\n- Too fast\n- Too fast\n[3]', prompts[5])

    def test_refused(self):
        nothing = {'answers': [entry(i) for i in range(1, 6)]}
        for code, data, answers in (('input', {'answers': ['a'] * 4}, []), ('input', {'answers': ['a'] * 201}, []),
                                    ('input', {'answers': ['a'] * 4 + [' ']}, []), ('input', {'answers': 'abcdef'}, []),
                                    ('model', {'answers': ['a'] * 5}, [nothing]), ('model', {'answers': ['a'] * 5}, ['x', 'y'])):
            with self.assertRaises(Refused) as caught:
                self.go('find_themes', data, *answers)
            self.assertEqual(code, caught.exception.code)
