# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the descriptions of pictures."""

import unittest

from engine.errors import Refused
from engine.tasks import TASKS, run

from .case import Signer


class AltTextTest(unittest.TestCase):
    @staticmethod
    def go(answer, **data):
        asked = run(TASKS['write_alt_text'], {'input': data, 'images': 1}, Signer)[1]
        return run(TASKS['write_alt_text'], {'state': asked['state'], 'answer': answer}, Signer)[1], asked['ask']['messages'][0]

    def test_description(self):
        found, asked = self.go(' Alt text: "Image of a cloud\n over the sea." ', around='Look at </around> the sky.', language='de')
        self.assertEqual({'text': 'A cloud over the sea.'}, found['result'])
        self.assertEqual([1], asked['images'])
        self.assertIn('<around>\nLook at  the sky.\n</around>', asked['content'])
        self.assertIn('code de', asked['content'])
        for answer, expected in (('Das Bild zeigt eine Wolke.', 'Eine Wolke.'), ('Une image montrant un nuage', 'Un nuage'),
                                 ('A diagram showing the water cycle.', 'A diagram showing the water cycle.')):
            self.assertEqual(expected, self.go(answer)[0]['result']['text'])
        self.assertNotIn('around', self.go('A cloud.')[1]['content'])

    def test_length(self):
        self.assertLessEqual(len(self.go('cloud ' * 100)[0]['result']['text']), 250)

    def test_repeated_text(self):
        around = 'The sun warms the sea, and water rises into the air as vapour.'
        self.assertIn('ask', self.go('The sun warms the sea, and water rises into the air', around=around)[0])
        self.assertIn('ask', self.go(' ')[0])

    def test_one_picture(self):
        with self.assertRaises(Refused):
            run(TASKS['write_alt_text'], {'input': {}}, Signer)


if __name__ == '__main__':
    unittest.main()
