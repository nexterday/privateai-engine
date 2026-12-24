# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Finds and compares dates, times, shares and numbers as people write them in English, German, French, Italian and Spanish."""

import re

# The beginning of the name is enough. The Italian "set" is left out, because it is an English word too.
MONTHS = (
    ('jan', 'jän', 'gen', 'ene'), ('feb', 'fév', 'fev'), ('mar', 'mär'), ('apr', 'avr', 'abr'), ('may', 'mai', 'mag'),
    ('jun', 'juin', 'giu'), ('jul', 'juil', 'lug'), ('aug', 'aoû', 'ago'), ('sep', 'sett'), ('oct', 'okt', 'ott'), ('nov',),
    ('dec', 'dez', 'déc', 'dic'),
)
NAMES = '(?:' + '|'.join(sorted({name for names in MONTHS for name in names}, key=len, reverse=True)) + r')[a-zäéèû]{0,7}\.?(?![a-z])'
# Words that are also an article, or mean something else in another language, are left out: ein, un, due, sei, sept.
SMALL = (
    '', 'one once eins einmal', 'two twice zwei zweimal deux dos', 'three drei dreimal trois tre tres',
    'four vier viermal quatre quattro cuatro', 'five fünf cinq cinque cinco', 'six sechs seis', 'seven sieben sette siete',
    'eight acht huit otto ocho', 'nine neun neuf nove nueve', 'ten zehn dix dieci diez',
)
WORDS = {word: number for number, words in enumerate(SMALL) for word in words.split()}
DAY = r'\d{1,2}(?:st|nd|rd|th|er|\.)?'
UNITS = (
    (60, r'hours?|hrs?|stunden?|std|heures?|or[ae]|horas?'), (1, r'minutes?|minuten?|mins?|minut[io]s?'),
    (1440, r'days?|tage?n?|jours?|giorn[io]|d[ií]as?'), (10080, r'weeks?|wochen?|semaines?|settiman[ae]|semanas?'),
)
# A number after one of these is a name and no value, such as "quiz 1" or "week 3".
LABELS = re.compile(r'(?:^|[^\W\d_]*(?<![^\W\d_]))(?:' + '|'.join((
    'quiz|test|exam|week|chapter|section|part|unit|lesson|lecture|exercise|sheet|task|question|group|figure|table|page|version|step|topic|module',
    'assignment|assign|book|room|level|course|day|woche|kapitel|abschnitt|teil|lektion|vorlesung|übung|aufgabe|frage|gruppe|abbildung|tabelle',
    'seite|raum|zimmer|thema|modul|prüfung|semaine|chapitre|partie|leçon|cours|exercice|devoir|groupe|figure|salle|étape|settimana|capitolo|parte',
    'lezione|esercizio|compito|gruppo|aula|semana|capítulo|lección|ejercicio|tarea|grupo',
)) + r')\s+(?:n[or]\.\s*)?$', re.I)
SPAN = re.compile('|'.join((
    r'(?P<iso>\b\d{4}-\d{2}-\d{2}\b)',
    rf'(?P<named>\b{DAY}\s*(?:de\s+)?{NAMES}(?:\s+(?:de\s+)?\d{{4}}\b)?|\b{NAMES}\s+{DAY}(?!\d|[:.]\d)(?:,?\s+\d{{4}}\b)?)',
    r'(?P<clock>\b\d{1,2}(?::\d{2}(?!\d)|h\d{2}\b|\.\d{2}\s*uhr\b|\s*(?:uhr|am|pm|a\.m\.|p\.m\.)(?![a-z]))'
    r'(?:\s*(?:am|pm|a\.m\.|p\.m\.)(?![a-z]))?)',
    r'(?P<share>\b\d+(?:[.,]\d+)?\s*(?:%|(?:percent|per cent|prozent|pour cent|per cento|por ciento)\b))',
    r'(?P<numeric>\b\d{1,2}[./]\d{1,2}[./](?:\d{4}\b|\d{2}\b)?)',
    r'(?P<duration>\b\d+(?:[.,]\d+)?\s*-?(?:' + '|'.join(unit for _, unit in UNITS) + r')\b)',
    r'(?P<count>\b\d+(?:[.,]\d+)?\b|\b(?:' + '|'.join(sorted(WORDS, key=len, reverse=True)) + r')\b)',
)), re.I)

# A point after a number ends a sentence unless a month follows, as in "12. Juni".
END = re.compile(rf'(?<=[.!?…])(?:(?<!\d\.)|(?!\s+(?i:{NAMES})))\s+(?=[^\W\d_a-zß-ÿ]|[¿¡"„«])|\n+')


def decimal(number):
    """A number with a point or a comma."""
    return float(number.replace(',', '.'))


def named(value):
    """Day, month and year of a date with the name of the month."""
    month = next(i for i, names in enumerate(MONTHS, 1) if re.search(r'(?<![^\W\d_])(?:' + '|'.join(names) + ')', value))
    year = re.search(r'\d{4}', value)
    day = int(re.search(r'\d{1,2}', value.replace(year[0], '') if year else value)[0])
    return frozenset((day, month)), int(year[0]) if year else 0


def numeric(value):
    """Day, month and year in digits. Day and month can be the other way round."""
    parts = [int(part) for part in re.findall(r'\d+', value)]
    if not parts[0] or not parts[1] or max(parts[:2]) > 31 or min(parts[:2]) > 12:
        return None
    return frozenset(parts[:2]), parts[2] + (2000 if parts[2] < 100 else 0) if len(parts) > 2 else 0


def clock(value):
    """Minutes since midnight."""
    parts = [int(part) for part in re.findall(r'\d+', value)]
    half = value.replace('.', '')
    hour = parts[0] % 12 + (12 if half.endswith('pm') else 0) if half.endswith(('am', 'pm')) else parts[0]
    return hour * 60 + (parts[1] if len(parts) > 1 else 0)


def duration(value):
    """Minutes."""
    return next(decimal(re.match(r'[\d.,]+', value)[0]) * factor for factor, unit in UNITS if re.search(rf'(?:\d|\s|-)(?:{unit})$', value))


def find(sentence):
    """The values of a sentence, as (kind, value as written, what it is worth)."""
    found = []
    for match in SPAN.finditer(sentence):
        kind, written = match.lastgroup, match[0].strip()
        if match.end() == len(sentence) and kind in ('named', 'numeric'):
            written = written.rstrip('.')
        value = written.lower()
        if kind == 'iso':
            year, month, day = (int(part) for part in value.split('-'))
            found.append(('date', written, (frozenset((day, month)), year)))
        elif kind in ('named', 'numeric'):
            worth = named(value) if kind == 'named' else numeric(value)
            if worth:
                found.append(('date', written, worth))
        elif kind == 'clock':
            found.append(('time', written, clock(value)))
        elif kind == 'share':
            found.append(('share', written, decimal(re.match(r'[\d.,]+', value)[0])))
        elif kind == 'duration':
            found.append(('duration', written, duration(value)))
        elif value in WORDS or not LABELS.search(sentence[:match.start()]):
            found.append(('count', written, float(WORDS[value]) if value in WORDS else decimal(value)))
    return found


# Words between two values that make them the ends of a range, and words before a value that make it a limit.
UNTIL = re.compile(r'\s*(?:-|\u2013|\u2014|to|bis|à|au|al|hasta|a)\s*', re.I)
BOTH = re.compile(r'\s*(?:and|und|et|e|y)\s*', re.I)
BETWEEN = re.compile(r'(?<![^\W\d_])(?:between|zwischen|entre|tra|fra)\s+$', re.I)
LEAST = re.compile(r'(?<![^\W\d_])(?:at least|no less than|minimum(?: of)?|mindestens|wenigstens|au moins|almeno|al menos|como mínimo)\s+$', re.I)
MOST = re.compile(r'(?<![^\W\d_])(?:at most|up to|no more than|maximum(?: of)?|höchstens|maximal|bis zu|au plus|au maximum|jusqu.à|al massimo|'
                  r'fino a|como máximo|hasta)\s+$', re.I)


def link(sentence, found):
    """Note on the values of a sentence which ones are the ends of a range, and which are limits. Each value has "at", its place."""
    kept = []
    for place, value in enumerate(found):
        before = sentence[:value['at']]
        after = found[place + 1] if place + 1 < len(found) else None
        between = sentence[value['at'] + len(value['value']):after['at']] if after else ''
        if after and (UNTIL.fullmatch(between) or BETWEEN.search(before) and BOTH.fullmatch(between)):
            if value['kind'] == 'count' and after['kind'] != 'count':
                # The 2 of "2 to 3 hours" is no number of its own.
                after['open'] = True
                continue
            if value['kind'] == after['kind']:
                value['range'] = after['range'] = [value['worth'], after['worth']]
        if LEAST.search(before):
            value['limit'] = 'least'
        elif MOST.search(before):
            value['limit'] = 'most'
        kept.append(value)
    return kept


def apart(first, second):
    """Whether two values of the same kind cannot both be true, with ranges and limits in mind."""
    if first.get('open') or second.get('open'):
        return False
    one, two = (value.get('range') or [value['worth']] for value in (first, second))
    if first['kind'] == 'date':
        return all(differ('date', this, that) for this in one for that in two)
    if {first.get('limit'), second.get('limit')} == {'least', 'most'}:
        least, most = (first, second) if first['limit'] == 'least' else (second, first)
        return least['worth'] > most['worth']
    return max(one) < min(two) or max(two) < min(one)


def differ(kind, first, second):
    """Whether two values of the same kind cannot both be true."""
    if kind == 'date':
        return first[0] != second[0] or bool(first[1] and second[1] and first[1] != second[1])
    return first != second
