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
