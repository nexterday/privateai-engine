# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""The kinds of exam questions: what the model is told, which fields it fills in, and what makes an answer usable.

The fields are flat and few, because small models lose their way in nested lists.
"""

import re

from .wording import clean, clean_list, differ, lists_answers, tells

TEXT = {'type': 'string'}
TEXTS = {'type': 'array', 'items': TEXT}
QUESTION_MARK = re.compile('[?\u037e\u061f\uff1f]')


class Kind:
    """A kind of question."""

    rules = ''
    fields = {}

    def read(self, raw):
        """The question a model wrote, as a dictionary with at least question and explanation. None when it is not usable."""
        raise NotImplementedError


class MultipleChoice(Kind):
    """One right answer. Every wrong answer says why it is wrong."""

    wrong = 3
    least = 2
    rules = (
        'Multiple choice: "answer" is the one right answer, "why" says why it is right. "wrong1" to "wrong3" are wrong answers that '
        'show typical mistakes, and "whywrong1" to "whywrong3" explain to the learner in one sentence what the mistake is. All '
        'answers have about the same length and form. Never use "all of the above" or "none of the above".')
    fields = {'question': TEXT, 'answer': TEXT, 'why': TEXT, 'wrong1': TEXT, 'whywrong1': TEXT, 'wrong2': TEXT, 'whywrong2': TEXT,
              'wrong3': TEXT, 'whywrong3': TEXT}

    def read(self, raw):
        question, answer = clean(raw.get('question')), clean(raw.get('answer'), 500)
        wrong = []
        for number in range(1, self.wrong + 1):
            text, why = clean(raw.get(f'wrong{number}'), 500), clean(raw.get(f'whywrong{number}'))
            # A wrong answer without an explanation teaches nothing, and one that repeats another answer is no choice.
            if text and why and differ([answer, *(entry['text'] for entry in wrong), text]):
                wrong.append({'text': text, 'why': why})
        if not question or not answer or lists_answers(question) or len(wrong) < self.least:
            return None
        # "Which is heavier, sand or gravel?" names all answers and gives none away.
        if tells(question, answer) and not any(tells(question, entry['text']) for entry in wrong):
            return None
        return {'question': question, 'answer': answer, 'explanation': clean(raw.get('why')), 'wrong': wrong}


class TrueFalse(Kind):
    """A statement that is true or false."""

    rules = (
        'True or false: decide first with "correct" whether you write a true or a false statement, and mix both. "statement" is one '
        'sentence that claims something, not a question, and that is clearly true or clearly false. It ends with a full stop and has no '
        'words like always, never or usually. When "correct" is true, it says what the material says. When "correct" is false, it '
        'contradicts the material in one point. "explanation" says in one sentence what is right.')
    # The order matters: a model that wrote the statement first often judged it wrongly afterwards.
    fields = {'correct': {'type': 'boolean'}, 'statement': TEXT, 'explanation': TEXT}

    def read(self, raw):
        statement, why, correct = clean(raw.get('statement')), clean(raw.get('explanation')), raw.get('correct')
        # Nothing is guessed, and nobody can answer "How deep is it?" with true or false.
        if not statement or not why or not isinstance(correct, bool) or QUESTION_MARK.search(statement) or lists_answers(statement):
            return None
        return {'question': statement, 'correct': correct, 'explanation': why}


class Matching(Kind):
    """Things that belong together."""

    pairs = 4
    least = 3
    rules = (
        'Matching: "question" tells learners what to match. "item1" to "item4" are things of the same sort, "match1" to "match4" in '
        'the same order what belongs to them, a few words each. Every match fits one item only. "explanation" says in one or two '
        'sentences how they belong together.')
    fields = {'question': TEXT, 'item1': TEXT, 'match1': TEXT, 'item2': TEXT, 'match2': TEXT, 'item3': TEXT, 'match3': TEXT,
              'item4': TEXT, 'match4': TEXT, 'explanation': TEXT}

    def read(self, raw):
        question = clean(raw.get('question'))
        pairs = [{'item': clean(raw.get(f'item{number}'), 500), 'match': clean(raw.get(f'match{number}'), 250)}
                 for number in range(1, self.pairs + 1)]
        pairs = [pair for pair in pairs if pair['item'] and pair['match']]
        # With the same match twice there would be more than one solution.
        if not question or len(pairs) < self.least or not all(differ([pair[side] for pair in pairs]) for side in ('item', 'match')):
            return None
        return {'question': question, 'explanation': clean(raw.get('explanation')), 'pairs': pairs}


class ShortAnswer(Kind):
    """An answer of a few words."""

    longest = 80
    alternatives = 5
    rules = (
        'Short answer: "answer" has one to three words and is the only right answer. "alternatives" lists other correct spellings or '
        'words for the same, or is empty. "explanation" says in one sentence why.')
    fields = {'question': TEXT, 'answer': TEXT, 'alternatives': TEXTS, 'explanation': TEXT}

    def read(self, raw):
        question, answer = clean(raw.get('question')), clean(raw.get('answer'))
        if not question or not answer or len(answer) > self.longest or tells(question, answer):
            return None
        others = []
        for other in clean_list(raw.get('alternatives')):
            if len(other) <= self.longest and len(others) < self.alternatives and differ([answer, *others, other]):
                others.append(other)
        return {'question': question, 'answer': answer, 'explanation': clean(raw.get('explanation')), 'alternatives': others}


class Essay(Kind):
    """An open question. Graders get a list of what a good answer contains."""

    rules = (
        'Essay: "question" is an open task for an answer of one to three paragraphs. "points" lists three to five things a good answer '
        'contains, for the person who grades it. "explanation" is feedback for learners after the exam: what a good answer pays '
        'attention to, in two or three sentences.')
    fields = {'question': TEXT, 'points': TEXTS, 'explanation': TEXT}

    def read(self, raw):
        question, points = clean(raw.get('question')), clean_list(raw.get('points'))
        return {'question': question, 'points': points, 'explanation': clean(raw.get('explanation'))} if question and points else None


KINDS = {'multichoice': MultipleChoice(), 'truefalse': TrueFalse(), 'match': Matching(), 'shortanswer': ShortAnswer(), 'essay': Essay()}
