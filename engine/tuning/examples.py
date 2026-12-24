# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Checks the examples and decides how a model is trained with them."""

import hashlib
import re
import unicodedata

from ..errors import Refused

# Below this number a model learns the wording by heart and little else.
LEAST = 50
MOST = 5000
QUESTION = 2000
ANSWER = 8000
INSTRUCTION = 2000


def plain(value, most):
    """A text without control characters except for line breaks and tabs."""
    if not isinstance(value, str) or not value.strip() or len(value) > most:
        raise Refused(400, 'A text is missing or too long')
    return ''.join(c for c in value if c in '\n\t' or unicodedata.category(c) not in ('Cc', 'Cs')).strip()


def mark(question):
    """The same for two questions that differ only in case, spaces and punctuation."""
    text = unicodedata.normalize('NFKC', question).casefold()
    return re.sub(r'[\W_]+', ' ', text).strip() or question


def check(raw):
    """Examples with only what is used, each question once. The last answer to a question counts."""
    if not isinstance(raw, list) or len(raw) > MOST:
        raise Refused(400, f'A list of up to {MOST} examples is needed')
    found = {}
    for pair in raw:
        if not isinstance(pair, dict):
            raise Refused(400, 'An example is wrong')
        question, answer = plain(pair.get('question'), QUESTION), plain(pair.get('answer'), ANSWER)
        found[mark(question)] = {'question': question, 'answer': answer}
    if len(found) < LEAST:
        raise Refused(422, f'At least {LEAST} different questions are needed', 'too_few')
    return found


def divide(found):
    """Examples to learn from, and a tenth that the model never sees, to find out whether it learned more than their wording.

    The choice depends only on the question. So an example that is held back stays held back when more are added, and two trainings
    can be compared.
    """
    order = sorted(found, key=lambda key: hashlib.sha256(key.encode('utf-8', 'replace')).digest())
    held = max(5, min(100, round(len(order) / 10)))
    return [found[key] for key in order[held:]], [found[key] for key in order[:held]]


def plan(count):
    """Settings for a number of examples. Few examples get fewer weights to learn and more rounds."""
    return {
        'rank': 8 if count < 300 else 16,
        'rounds': 4 if count < 300 else 3 if count < 1500 else 2,
        'rate': 1e-4,
        'gather': 4,
        'longest': 2048,
    }


def prepare(data):
    """A training from a request: pairs to learn from, pairs held back, instruction and settings."""
    learn, held = divide(check(data.get('pairs')))
    instruction = data.get('instruction') or ''
    return {
        'learn': learn,
        'held': held,
        'instruction': plain(instruction, INSTRUCTION) if instruction else '',
        'settings': plan(len(learn)),
    }
