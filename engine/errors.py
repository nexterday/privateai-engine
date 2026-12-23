# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Errors that are answers to a request, and a way to log unexpected ones without the text they carry."""

import traceback


class Refused(Exception):
    """A request that cannot be served. The message never repeats what was sent."""

    def __init__(self, status, message, code='bad_request'):
        super().__init__(message)
        self.status = status
        self.code = code


def where(error):
    """Kind and place of an error. Its message is left out, because it can hold a text of the request."""
    frames = traceback.extract_tb(error.__traceback__)
    place = f' in {frames[-1].filename.rsplit("/", 1)[-1]}:{frames[-1].lineno}' if frames else ''
    return type(error).__name__ + place
