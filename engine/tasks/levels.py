# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""The six levels of Bloom's taxonomy."""

LEVELS = {
    'remember': 'recall a fact, term or definition',
    'understand': 'explain, compare or summarise an idea in other words',
    'apply': 'use a rule or method in a new, concrete situation',
    'analyse': 'take something apart, find causes, patterns or relations',
    'evaluate': 'judge something by criteria and give reasons',
    'create': 'plan or make something new',
}


def explain(names):
    """Levels as a list for the model."""
    return '\n'.join(f'- {name}: {LEVELS[name]}' for name in names)
