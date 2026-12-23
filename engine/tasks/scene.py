# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""What the tasks for practice have in common: the scene a teacher described, the material, and what was said."""

from .base import choice, number, objects, text

LEARNER, PARTNER = SPEAKERS = ('learner', 'partner')
# What learners of a language understand and say at each level.
LEVELS = {
    'A1': 'Use only the most common words, the present tense and sentences of at most 7 words. Say one or two sentences.',
    'A2': 'Use everyday words and sentences of at most 10 words. Say one or two sentences.',
    'B1': 'Use common words and clear sentences. Say two or three sentences. Avoid idioms.',
    'B2': 'Speak naturally at a normal pace. Say two or three sentences.',
    'C1': 'Speak as with an educated native speaker, with idioms and nuance. Say two to four sentences.',
    'C2': 'Speak exactly as with an educated native speaker, with register and precise words. Say two to four sentences.',
}


def read_scene(data):
    """The texts a teacher wrote, and the settings."""
    scene = {name: text(data, name, 20000, 0) for name in ('role', 'situation', 'briefing', 'goals')}
    scene['language'] = text(data, 'language', 100, 0)
    scene['level'] = choice(data, 'level', LEVELS) if data.get('level') else ''
    return scene


def read_passages(data):
    """Passages of the material. Those with the same source are parts of the same page."""
    return [{'label': text(passage, 'label', 2000, 0), 'text': text(passage, 'text', 10000, 0),
             'source': number(passage, 'source', 1000000) if 'source' in passage else -place}
            for place, passage in enumerate(objects(data, 'passages', 50), 1)]


def read_turns(data, least=0):
    """What was said, in order."""
    return [{'speaker': choice(turn, 'speaker', SPEAKERS), 'text': text(turn, 'text', 20000, 0), 'date': text(turn, 'date', 40, 0)}
            for turn in objects(data, 'turns', 1000, least)]


def titled(scene, titles):
    """The texts of a teacher that are not empty, each with its title."""
    return [f'{title}:\n{scene[name]}' for name, title in titles.items() if scene[name]]


def numbered(passages):
    """Passages as the model reads them."""
    return '\n\n'.join(f'[{place}] {passage["label"]}\n{passage["text"]}' for place, passage in enumerate(passages, 1))
