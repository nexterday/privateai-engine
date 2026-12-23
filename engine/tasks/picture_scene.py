# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Decides what is seen in a scene. The model only chooses a kind of drawing and fills in words and numbers. The video worker draws them
with its own code, so nothing a model wrote is ever run as a program."""

from ..errors import Refused
from .base import Ask, Patient, message, read_object
from .video import describe_scene, describe_video, talk_about
from .wording import clean, dicts, line

TEXT, NUMBER = {'type': 'string'}, {'type': 'number'}
# What each kind of drawing is good for.
DRAWINGS = {
    'flow': 'steps or causes in order, joined by arrows; label is the step, text explains it in a few words',
    'cycle': 'steps that begin again after the last one; label is the step',
    'timeline': 'events in time; label is the time, text is what happens',
    'compare': 'two or three things side by side; label is the thing, text says what is special about it',
    'bars': 'amounts to compare; label is the thing, value is the amount, ylabel is the unit',
    'plot': 'a curve; points are its coordinates from left to right, xlabel and ylabel name the axes',
    'formula': 'formulas or lines of a calculation; label is the line, text explains it in a few words',
}
# Items of a drawing: usually two to seven.
FEWEST, FEWEST_OF = 2, {'cycle': 3, 'formula': 1}
MOST, MOST_OF = 7, {'compare': 3, 'bars': 10}
MOST_POINTS = 100
MOST_LABEL, MOST_TEXT = 60, 140
# Characters of the description of a clip. Video models leave out what is longer.
MOST_FILM = 1200
SCHEMA = {'type': 'object', 'required': ['kind', 'items', 'points', 'xlabel', 'ylabel'], 'properties': {
    'kind': {'type': 'string', 'enum': list(DRAWINGS)},
    'items': {'type': 'array', 'minItems': 3, 'maxItems': max(MOST_OF.values()), 'items': {
        'type': 'object', 'required': ['label', 'text', 'value'], 'properties': {'label': TEXT, 'text': TEXT, 'value': NUMBER}}},
    'points': {'type': 'array', 'maxItems': MOST_POINTS, 'items': {
        'type': 'object', 'required': ['x', 'y'], 'properties': {'x': NUMBER, 'y': NUMBER}}},
    'xlabel': TEXT,
    'ylabel': TEXT,
}}


def drawable(value):
    """A number that can be drawn, or None."""
    fits = isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e12
    return float(value) if fits else None


def read_items(raw, measured):
    """The usable items. Some kinds need an amount for each."""
    items = []
    for item in dicts(raw):
        label, value = line(item.get('label'), MOST_LABEL), drawable(item.get('value')) if measured else 0.0
        if label and value is not None and value >= 0:
            items.append({'label': label, 'text': line(item.get('text'), MOST_TEXT), 'value': value})
    return items


def read_points(raw):
    """The usable points of a curve, from left to right."""
    points = [[drawable(point.get('x')), drawable(point.get('y'))] for point in dicts(raw)[:MOST_POINTS]]
    points = sorted((point for point in points if None not in point), key=lambda point: point[0])
    # Points above each other are no curve.
    return points if points and points[0][0] < points[-1][0] else []


def read_drawing(raw):
    """A drawing with only what can be drawn. None when there is nothing."""
    kind = raw.get('kind')
    if not isinstance(kind, str) or kind not in DRAWINGS:
        return None
    items = [] if kind == 'plot' else read_items(raw.get('items'), kind == 'bars')[:MOST_OF.get(kind, MOST)]
    points = read_points(raw.get('points')) if kind == 'plot' else []
    if not points if kind == 'plot' else len(items) < FEWEST_OF.get(kind, FEWEST):
        return None
    return {'kind': kind, 'items': items, 'points': points, 'xlabel': line(raw.get('xlabel'), MOST_LABEL),
            'ylabel': line(raw.get('ylabel'), MOST_LABEL)}


class PlanDrawing(Patient):
    """Chooses a drawing for a scene and fills in its words and numbers."""

    name = 'plan_drawing'
    failure = 'The model planned nothing that can be drawn'

    def start(self, data, images):
        kinds = '\n'.join(f'- {kind}: {use}.' for kind, use in DRAWINGS.items())
        return self.begin(prompt=(
            f'{describe_video(data)}\n\nPlan the drawing for one scene of this video.\n{describe_scene(read_scene(data))}\n\n'
            f'Choose the kind that shows it best:\n{kinds}\n'
            'Labels have one to five words. Use only numbers from the texts above, never invented ones. '
            'Leave empty what the kind does not need.'))

    @staticmethod
    def ask(memory):
        return Ask(talk_about(memory['prompt'], True), SCHEMA, temperature=0.1, memory=memory)

    @staticmethod
    def read(memory, answer):
        drawing = read_drawing(read_object(answer) or {})
        return drawing and {'drawing': drawing}


class DescribeClip(Patient):
    """Describes the clip of a scene to a video model. Such models understand English best and see only this text."""

    name = 'describe_clip'
    failure = 'The model described no clip'

    def start(self, data, images):
        return self.begin(prompt=(
            f'A short silent film clip is shown in one scene of an educational video.\n{describe_scene(read_scene(data))}\n\n'
            'Describe the clip for a video model, in English and in one paragraph of 40 to 80 words: one subject, one simple movement, '
            'the place, the light, and how the camera moves. Show something real and calm that fits the scene. No text, letters, numbers, '
            'charts, logos or screens. No known people, and no faces close up. Write only the description.'))

    @staticmethod
    def ask(memory):
        return Ask(talk_about(memory['prompt']), memory=memory)

    @staticmethod
    def read(memory, answer):
        found = line(answer, MOST_FILM)
        return {'text': found} if found else None


class DescribePicture(Patient):
    """Says what a picture of the teacher shows, so that the plan can use it."""

    name = 'describe_picture'
    images = 1
    failure = 'The model did not describe the picture'

    def start(self, data, images):
        if images != 1:
            raise Refused(422, 'This task needs one image', 'input')
        return self.begin()

    @staticmethod
    def ask(memory):
        return Ask([message('user', 'Describe in at most 80 words what this picture shows, for somebody who plans an educational video '
                            'with it. Read out any text and labels in it.', [1])], memory=memory)

    @staticmethod
    def read(memory, answer):
        found = clean(answer, 4000)
        return {'text': found} if found else None


def read_scene(data):
    """The scene from the input."""
    scene = data.get('scene')
    if not isinstance(scene, dict):
        raise Refused(422, 'The field scene must be an object', 'input')
    return scene
