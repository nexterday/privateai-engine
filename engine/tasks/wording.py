# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Reads and compares the texts a model writes."""

import math
import re
from decimal import ROUND_HALF_UP, Decimal

LISTED = re.compile(r'(?<![^\W\d_])a[).:]\s.*(?<![^\W\d_])b[).:]\s', re.IGNORECASE | re.DOTALL)
CONTROL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f]+')
SPACE = re.compile(r'[\s\x00-\x1f\x7f-\x9f]+')
# What people and models write differently when they quote: spaces, quotation marks and dots.
QUOTING = re.compile(r'[\s"\'.…«»‘’‚‛“”„‟‹›]+')
STAGE = re.compile(r'(?<!\*)\*[^*\n]{1,200}\*(?!\*)')
NAMED = re.compile(r'^(?:according to the (?:material|text|source|passage)s?,?\s+|(?:as )?the (?:material|text|source|passage)s? '
                   r'(?:clearly |also )?(?:states?|says?|explains?|mentions?|notes?|describes?|indicates?|shows?|confirms?|specif(?:y|ies)),?\s+that\s+)', re.IGNORECASE)
MARKS = re.compile(r'[*_#`]+')
SPEAKER = re.compile(r'^\s*(partner|assistant|coach)\s*:\s*', re.IGNORECASE)


def clean(value, most=2000):
    """A text of limited length. Empty when the model wrote something else."""
    return value.replace('\0', '').strip()[:most].strip() if isinstance(value, str) else ''


def tidy(value, most):
    """A longer text of limited length, without control characters and with at most one empty line in a row."""
    if not isinstance(value, str):
        return ''
    value = CONTROL.sub('', value.replace('\r\n', '\n').replace('\r', '\n'))
    value = re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+\n', '\n', value))
    return value.strip()[:most].strip()


def line(value, most):
    """One line of limited length. Three dots in one sign show that something was cut."""
    if not isinstance(value, str):
        return ''
    value = SPACE.sub(' ', value).strip()
    return value if len(value) <= most else value[:most - 1].rstrip() + '\u2026'


def spoken(value, most):
    """What somebody says in a role, without stage directions, marks and a name in front."""
    if not isinstance(value, str):
        return ''
    return tidy(SPEAKER.sub('', MARKS.sub('', STAGE.sub('', value))), most).strip(' "\u201c\u201d')


def numeric(value):
    """The number a model wrote, also as a text. None when it is no number."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        value = float(value)
    except (ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def points(value, most):
    """The points a model gave. None when they are not possible."""
    value = numeric(value)
    if value is None or not 0 <= value <= most:
        return None
    # The way people round: 6.255 becomes 6.26.
    return float(Decimal(str(value)).quantize(Decimal('0.01'), ROUND_HALF_UP))


def written(content, quote):
    """Whether a quotation is in a written text. Signs count, because they matter in a formula. Spaces, quotation marks and capital
    letters do not."""
    content, quote = (QUOTING.sub(' ', value.lower()).strip() for value in (content, quote))
    return quote != '' and quote in content


def words(value):
    """Only the words of a text, in small letters."""
    return re.sub(r'[\W_]+', ' ', value.lower()).strip()


def said(content, quote):
    """Whether a quotation is in something that was said. Only the words count, because nobody speaks punctuation."""
    content, quote = words(content), words(quote)
    return quote != '' and f' {quote} ' in f' {content} '


def clean_list(values, most=500):
    """The texts of a list that are not empty."""
    return [found for found in (clean(value, most) for value in values) if found] if isinstance(values, list) else []


def dicts(value):
    """The objects of a list. A model may write anything."""
    return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []


def plain(value):
    """The form for comparisons: small letters and single spaces."""
    return ' '.join(value.split()).lower()


def differ(values):
    """Whether no text is there twice. A full stop or question mark at the end makes no difference."""
    forms = [plain(value).rstrip(' .?') for value in values]
    return len(set(forms)) == len(forms)


def lists_answers(question):
    """Whether a question already holds its answers, such as "A) one B) two"."""
    return bool(LISTED.search(question))


def tells(question, answer):
    """Whether a question holds every word of an answer that matters, also with another ending."""
    asked, sought = ({word[:5] for word in words(value).split() if len(word) > 3 and not word.isdigit()} for value in (question, answer))
    return bool(sought) and sought <= asked


def contains(term, content):
    """Whether whole words are in a content. Both in the form for comparisons."""
    return term in content and bool(re.search(r'(?<![^\W_])' + re.escape(term) + r'(?![^\W_])', content))


def bare(value):
    """An explanation for learners without "The material states that". They never saw the material."""
    found = NAMED.sub('', value)
    return found[:1].upper() + found[1:]


def shorten(value, most):
    """The beginning of a text, up to the last whole word."""
    if len(value) <= most:
        return value
    begin = value[:most - 3]
    return (begin[:begin.rfind(' ') + 1] or begin) + '...'


def enclose(name, content):
    """Material between two marks. It cannot close them itself."""
    return f'<{name}>\n' + re.sub(f'</?{name}>', '', content, flags=re.IGNORECASE) + f'\n</{name}>'
