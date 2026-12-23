# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Puts texts together that mean much the same. Works with vectors of a search model and asks no other model."""

import math
from operator import mul

from ..errors import Refused
from .base import Result, Task

MOST = 300
MOST_NUMBERS = 4096
# Tried with nomic-embed-text: questions that ask for the same thing start at about 0.7, others can reach 0.83. No limit separates
# the two for sure, so a person has to look at every group.
CLOSE = 0.72
# Some search models give high values to any two texts. With enough texts to tell, the limit moves up with the usual value.
ENOUGH = 8
MARGIN = 0.3


def unit(vector):
    """A vector of length 1."""
    if not isinstance(vector, list) or not 1 <= len(vector) <= MOST_NUMBERS:
        raise Refused(422, 'A vector is missing or too long', 'input')
    if any(isinstance(number, bool) or not isinstance(number, (int, float)) or not -1e6 < number < 1e6 for number in vector):
        raise Refused(422, 'A vector holds something that is no usable number', 'input')
    length = math.sqrt(sum(map(mul, vector, vector)))
    if length < 1e-9:
        raise Refused(422, 'A vector is empty', 'input')
    return [number / length for number in vector]


def likeness(vectors):
    """How alike every two vectors are, as a table."""
    table = [[0.0] * len(vectors) for _ in vectors]
    for i, first in enumerate(vectors):
        for j in range(i):
            table[i][j] = table[j][i] = sum(map(mul, first, vectors[j]))
    return table


def limit(table):
    """From which likeness on two texts belong together."""
    if len(table) < ENOUGH:
        return CLOSE
    values = sorted(table[i][j] for i in range(len(table)) for j in range(i))
    usual = values[len(values) // 2]
    return max(CLOSE, usual + MARGIN * (1 - usual))


def group(table, least):
    """Join the two groups that are most alike on average, until none are alike enough. Returns lists of positions."""
    groups = {i: [i] for i in range(len(table))}
    table = [list(row) for row in table]
    best = {i: max(((table[i][j], -j) for j in groups if j != i), default=(-2.0, 0)) for i in groups}
    while len(groups) > 1:
        i = max(groups, key=lambda key: (best[key][0], -key))
        value, j = best[i][0], -best[i][1]
        if value < least:
            break
        i, j = min(i, j), max(i, j)
        weight, other = len(groups[i]), len(groups[j])
        for k in groups:
            if k not in (i, j):
                table[i][k] = table[k][i] = (weight * table[i][k] + other * table[j][k]) / (weight + other)
        groups[i] += groups.pop(j)
        del best[j]
        for k in groups:
            if k == i or -best[k][1] in (i, j):
                best[k] = max(((table[k][m], -m) for m in groups if m != k), default=(-2.0, 0))
            else:
                best[k] = max(best[k], (table[k][i], -i))
    return sorted(sorted(members) for members in groups.values())


class GroupTexts(Task):
    """Groups of texts that are alike, from their vectors."""

    name = 'group_texts'

    def start(self, data, images):
        vectors = data.get('vectors')
        if not isinstance(vectors, list) or not 1 <= len(vectors) <= MOST:
            raise Refused(422, f'Send vectors for 1 to {MOST} texts', 'input')
        vectors = [unit(vector) for vector in vectors]
        if len({len(vector) for vector in vectors}) != 1:
            raise Refused(422, 'All vectors must have the same length', 'input')
        table = likeness(vectors)
        return Result({'groups': [[position + 1 for position in members] for members in group(table, limit(table))]})
