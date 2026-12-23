# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Puts the scanned pages of a stack of exams together. Asks no model."""

from ..errors import Refused
from .base import Result, Task, entries, number

MOST_PAGES, MOST_BOOKLETS, MOST_NUMBER = 5000, 2000, 9999


class SortPages(Task):
    """Checks which pages of each booklet are there, twice or missing, and suggests a place for a page whose code could not be read."""

    name = 'sort_pages'

    def start(self, data, images):
        length = number(data, 'length', 99, 1)
        booklets = entries(data, 'booklets', MOST_BOOKLETS)
        if any(isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MOST_NUMBER for value in booklets):
            raise Refused(422, 'The numbers of the booklets are not usable', 'input')
        known, places = set(booklets), []
        for entry in entries(data, 'pages', MOST_PAGES):
            place = None
            if entry is not None:
                if not isinstance(entry, dict):
                    raise Refused(422, 'The entries of pages must be objects or null', 'input')
                place = (number(entry, 'booklet', MOST_NUMBER), number(entry, 'page', 99))
                if place[0] not in known or not 1 <= place[1] <= length:
                    place = None
            places.append(place)
        times = {}
        for place in filter(None, places):
            times[place] = times.get(place, 0) + 1
        guesses = self.guess(places, times, length)
        found = []
        for place, guess in zip(places, guesses):
            booklet, page = place or guess or (0, 0)
            state = 'double' if place and times[place] > 1 else 'sure' if place else 'guess' if guess else 'unknown'
            found.append({'booklet': booklet, 'page': page, 'state': state})
        begun = {place[0] for place in times}
        missing = [{'booklet': booklet, 'pages': [page for page in range(1, length + 1) if (booklet, page) not in times]}
                   for booklet in sorted(begun)]
        return Result({'pages': found, 'missing': [entry for entry in missing if entry['pages']],
                       'unused': sorted(known - begun)})

    @staticmethod
    def guess(places, times, length):
        """A scanner keeps the order, so a page without a code belongs between its neighbours when exactly that page is missing."""
        guesses, taken = [None] * len(places), set(times)
        for i, place in enumerate(places):
            if place:
                continue
            before = (places[i - 1] or guesses[i - 1]) if i else None
            after = places[i + 1] if i + 1 < len(places) else None
            options = []
            if before and before[1] < length:
                options.append((before[0], before[1] + 1))
            if after and after[1] > 1:
                options.append((after[0], after[1] - 1))
            options = [option for option in dict.fromkeys(options) if option not in taken]
            # Two different places are no guess.
            if len(options) == 1:
                guesses[i] = options[0]
                taken.add(options[0])
        return guesses
