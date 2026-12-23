# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Reads and compares the texts a model writes."""

import re

LISTED = re.compile(r'(?<![^\W\d_])a[).:]\s.*(?<![^\W\d_])b[).:]\s', re.IGNORECASE | re.DOTALL)


def clean(value, most=2000):
    """A text of limited length. Empty when the model wrote something else."""
    return value.replace('\0', '').strip()[:most].strip() if isinstance(value, str) else ''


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


def contains(words, content):
    """Whether whole words are in a content. Both in the form for comparisons."""
    return words in content and bool(re.search(r'(?<![^\W_])' + re.escape(words) + r'(?![^\W_])', content))


def shorten(value, most):
    """The beginning of a text, up to the last whole word."""
    if len(value) <= most:
        return value
    begin = value[:most - 3]
    return (begin.rsplit(None, 1)[0] if re.search(r'\s', begin) else begin) + '...'


def enclose(name, content):
    """Material between two marks. It cannot close them itself."""
    return f'<{name}>\n' + re.sub(f'</?{name}>', '', content, flags=re.IGNORECASE) + f'\n</{name}>'
