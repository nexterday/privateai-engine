# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Leads a task from its input to its result. A made-up model answers."""

import json
import unittest

from engine.tasks import TASKS, run


class Signer:
    """Keeps states as they are."""

    @staticmethod
    def seal(data):
        return json.dumps(data)

    @staticmethod
    def open(sealed):
        return json.loads(sealed)


class TaskCase(unittest.TestCase):
    def go(self, name, data, *answers):
        """Run a task. Returns the result and what the model was asked."""
        asked = []
        body = {'input': data}
        for answer in [*answers, None]:
            found = run(TASKS[name], body, Signer)[1]
            if 'result' in found:
                self.assertIsNone(answer, 'The task ended before all answers were used')
                return found['result'], asked
            asked.append(found['ask'])
            answer = answer if isinstance(answer, str) else json.dumps(answer)
            body = {'state': found['state'], 'answer': answer}
        self.fail('The task asks for another answer')
