# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""What every task is built from."""

import json

from ..errors import Refused


class Ask:
    """A question for the language model. The client puts it to a model and comes back with the answer."""

    def __init__(self, messages, schema=None, temperature=0.2, long=False, memory=None):
        self.messages = messages
        self.schema = schema
        self.temperature = temperature
        self.long = long
        # What the task needs to know when the answer arrives.
        self.memory = memory or {}


class Result:
    """The checked end of a task."""

    def __init__(self, data):
        self.data = data


class Task:
    """A task. It keeps nothing in itself: whatever it must remember goes into the memory of an Ask."""

    name = ''
    # Goes up when an old state would no longer be understood.
    version = 1
    # Highest number of questions to the model.
    steps = 1
    # Highest number of images. The engine only knows how many there are and names them by number, from 1.
    images = 0

    def start(self, data, images):
        """Begin with the input of the client. Returns an Ask or a Result."""
        raise NotImplementedError

    def resume(self, memory, answer):
        """Go on with the answer of the model. Returns an Ask or a Result."""
        raise NotImplementedError


class Patient(Task):
    """Asks again once when the answer cannot be used."""

    steps = 2
    # What to say when the second answer is no better.
    failure = 'The model gave no usable answer'

    @staticmethod
    def ask(memory):
        """The question, made from the memory alone."""
        raise NotImplementedError

    @staticmethod
    def read(memory, answer):
        """The data of the result, or None when the answer cannot be used."""
        raise NotImplementedError

    def begin(self, **memory):
        """The first question."""
        return self.ask({**memory, 'again': False})

    def resume(self, memory, answer):
        found = self.read(memory, answer)
        if found is not None:
            return Result(found)
        if not memory['again']:
            return self.ask({**memory, 'again': True})
        raise Refused(422, self.failure, 'model')


def message(role, content, images=()):
    """A message for the model, with the numbers of the images it is about."""
    entry = {'role': role, 'content': content}
    if images:
        entry['images'] = list(images)
    return entry


def text(data, name, most, least=1):
    """A text from the input."""
    value = data.get(name, '')
    if not isinstance(value, str):
        raise Refused(422, f'The field {name} must be a text', 'input')
    value = value.replace('\0', '').strip()
    if not least <= len(value) <= most:
        raise Refused(422, f'The field {name} must have {least} to {most} characters', 'input')
    return value


def entries(data, name, most, least=0):
    """A list from the input."""
    value = data.get(name, [])
    if not isinstance(value, list) or not least <= len(value) <= most:
        raise Refused(422, f'The field {name} must be a list with {least} to {most} entries', 'input')
    return value


def objects(data, name, most, least=0):
    """A list of objects from the input."""
    values = entries(data, name, most, least)
    if not all(isinstance(value, dict) for value in values):
        raise Refused(422, f'The entries of {name} must be objects', 'input')
    return values


def number(data, name, most, least=0):
    """A whole number from the input."""
    value = data.get(name, least)
    if isinstance(value, bool) or not isinstance(value, int) or not least <= value <= most:
        raise Refused(422, f'The field {name} must be a number from {least} to {most}', 'input')
    return value


def amount(data, name, most):
    """A number from the input that may have decimals."""
    value = data.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= most:
        raise Refused(422, f'The field {name} must be a number from 0 to {most}', 'input')
    return value


def choice(data, name, allowed):
    """One of several words from the input."""
    value = data.get(name)
    if not isinstance(value, str) or value not in allowed:
        raise Refused(422, f'The field {name} must be one of: ' + ', '.join(allowed), 'input')
    return value


def read_object(answer):
    """The first JSON object in the answer of a model, which may write something around it. None when there is none."""
    decoder = json.JSONDecoder()
    position = answer.find('{')
    # An answer full of brackets must not cost much time.
    for _ in range(50):
        if position < 0:
            break
        try:
            found = decoder.raw_decode(answer, position)[0]
            return found if isinstance(found, dict) else None
        except (ValueError, RecursionError):
            position = answer.find('{', position + 1)
    return None
