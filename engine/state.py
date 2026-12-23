# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""The state of a task between two requests. The client carries it, so the engine remembers nothing.

It is signed, so nobody can change it on the way, but it is not encrypted: it goes back to the client that sent the texts in it.
"""

import base64
import hashlib
import hmac
import json
import time
import zlib

from .errors import Refused

MAX_STATE = 1024 * 1024
LIFETIME = 24 * 3600


def encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def decode(text):
    return base64.b64decode(text + '=' * (-len(text) % 4), b'-_', validate=True)


class Signer:
    """Signs states and reads them again."""

    def __init__(self, key, limit=MAX_STATE):
        # A key of its own, so that a signature says nothing about the access key.
        self.key = hmac.new(key.encode('utf-8'), b'privateai-engine state 1', hashlib.sha256).digest()
        self.limit = limit

    def sign(self, text):
        return encode(hmac.new(self.key, text.encode('ascii'), hashlib.sha256).digest())

    def seal(self, data):
        """Turn data into a state."""
        raw = json.dumps({**data, 'until': int(time.time()) + LIFETIME}, ensure_ascii=False).encode('utf-8', 'replace')
        text = encode(zlib.compress(raw))
        state = text + '.' + self.sign(text)
        if len(state) > self.limit:
            raise Refused(413, 'There is too much material for this task', 'too_large')
        return state

    def open(self, state):
        """Read a state that this engine, or another one with the same key, has signed."""
        if not isinstance(state, str) or len(state) > self.limit or not state.isascii():
            raise Refused(400, 'The state is missing or too large')
        text, _, signature = state.partition('.')
        # Nothing is unpacked before the signature is known to be right.
        if not hmac.compare_digest(self.sign(text), signature):
            raise Refused(409, 'The state was changed, or comes from an engine with another key', 'state')
        data = json.loads(zlib.decompress(decode(text)))
        if data['until'] < time.time():
            raise Refused(409, 'The state is too old', 'state')
        return data
