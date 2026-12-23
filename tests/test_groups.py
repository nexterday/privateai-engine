# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the groups of texts that are alike."""

import math
import random
import unittest

from engine.errors import Refused
from .case import TaskCase


def turned(degrees, length=1.0):
    """A vector in a plane. Two of them are as alike as the cosine of the angle between them."""
    return [length * math.cos(math.radians(degrees)), length * math.sin(math.radians(degrees))]


class GroupTextsTest(TaskCase):
    def groups(self, *vectors):
        return self.go('group_texts', {'vectors': list(vectors)})[0]['groups']

    def test_groups(self):
        self.assertEqual([[1]], self.groups([3, 4]))
        self.assertEqual([[1, 3], [2]], self.groups(turned(0), turned(90), turned(10, 7)))
        # The average counts: 60 degrees from the first is too far, though each neighbour is close.
        self.assertEqual([[1, 2], [3]], self.groups(turned(0), turned(20), turned(60)))

    def test_model_with_high_values(self):
        chance = random.Random(5)
        vectors = [[3 + chance.gauss(0, 1) for _ in range(200)] for _ in range(12)]
        vectors.append([number + 0.01 for number in vectors[0]])
        self.assertEqual(12, len(self.groups(*vectors)))

    def test_refused(self):
        for vectors in (None, [], [[]], [[0, 0]], [[1, 2], [1]], [['1']], [[True]], [[float('nan')]], [[1e300]], [[1]] * 301):
            with self.assertRaises(Refused, msg=str(vectors)[:40]):
                self.go('group_texts', {'vectors': vectors})


if __name__ == '__main__':
    unittest.main()
