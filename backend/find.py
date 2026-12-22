"""One course search for every picker in both apps.

Codes match with or without spaces and leading zeros, so VEN 3, ven 003, ven3
and VEN003 all mean VEN 003. Any other query word has to start a word of the
code or title (wine -> Wine Science) or sit inside one (making -> Winemaking).
Short words, numbers and subject codes only match at the start of a word, so
"ven 3" doesn't find "Prevention".

Best matches come first:
  0. the exact code
  1. codes that start with the query (VEN -> every VEN class)
  2. every word starts a word of the code or title
  3. some word is only found inside a title word
Ties go to undergraduate classes, then lower division, then shorter matched
words (cal -> Calculus before California), then catalog order.

web/app/search.ts follows the same rules. tests/fixtures/search_cases.json is
run against both so the two apps keep answering the same way.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left

_STRIP = re.compile(r"[^0-9A-Za-z]")
_ZEROS = re.compile(r"(?<=[A-Z])0+(?=[0-9])")
_WORD = re.compile(r"[a-z0-9]+")
_LEAD = re.compile(r"^0+(?=[0-9])")


def code_key(text):
    """VEN 003, VEN 3, ven3 and 'ven 03' all become VEN3."""
    return _ZEROS.sub("", _STRIP.sub("", fold(text)).upper())


def fold(text):
    """Calderón -> calderon, so accents never block a match."""
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def words(text):
    """Lowercase words. Numbers drop leading zeros so 003 matches 3."""
    return [_LEAD.sub("", w) for w in _WORD.findall(fold(text))]


def _number(code):
    digits = re.sub(r"\D", "", code.split()[-1])[:3] if " " in code else ""
    return int(digits or 0)


class Index:
    """Pre-normalized course list. Build once, search on every keystroke."""

    def __init__(self, courses):
        """courses: {code: {"title": ..., "undergraduate": ...}}."""
        self.codes, self.order = [], []
        keys, titles, parts = [], {}, {}
        for i, (code, course) in enumerate(courses.items()):
            self.codes.append(code)
            keys.append((code_key(code), i))
            self.order.append((course.get("undergraduate") is False, _number(code) >= 100))
            for w in set(words(course.get("title", ""))):
                titles.setdefault(w, set()).add(i)
            for w in set(words(code)):
                parts.setdefault(w, set()).add(i)
        self.keys = sorted(keys)
        self.exact = {}
        for k, i in keys:
            self.exact.setdefault(k, i)
        self.titles, self.parts = titles, parts
        self.title_words, self.part_words = sorted(titles), sorted(parts)
        self.subjects = {code.split()[0].lower() for code in self.codes}
        self._cache = {}

    @staticmethod
    def _starting(vocab, postings, word):
        """{course: shortest word starting with this query word}."""
        found = {}
        for token in vocab[bisect_left(vocab, word):]:
            if not token.startswith(word):
                break
            for i in postings[token]:
                if len(token) < found.get(i, 99):
                    found[i] = len(token)
        return found

    def _word(self, word):
        """(starts a code or title word, only inside a title word) for one query word."""
        hit = self._cache.get(word)
        if hit is None:
            strong = self._starting(self.part_words, self.parts, word)
            for i, n in self._starting(self.title_words, self.titles, word).items():
                strong[i] = min(n, strong.get(i, 99))
            weak = {}
            inside = len(word) >= 3 and word.isalpha() and word not in self.subjects
            for token in self.title_words if inside else ():
                if word in token and not token.startswith(word):
                    for i in self.titles[token]:
                        if i not in strong:
                            weak[i] = min(len(token), weak.get(i, 99))
            hit = self._cache[word] = (strong, weak)
            if len(self._cache) > 4096:
                self._cache.clear()
        return hit

    def ranked(self, query):
        """[(tier, code)] for every match, best first."""
        key, terms = code_key(query), words(query)
        if not key:
            return []
        tier, length = {}, {}
        start = bisect_left(self.keys, (key, -1))
        for k, i in self.keys[start:]:
            if not k.startswith(key):
                break
            tier[i] = 0 if k == key else 1
            length[i] = 0
        strong_all = weak_all = None
        for term in terms:
            strong, weak = self._word(term)
            both = strong.keys() | weak.keys()
            weak_all = both if weak_all is None else weak_all & both
            strong_all = set(strong) if strong_all is None else strong_all & strong.keys()
            for i in both:
                length[i] = length.get(i, 0) + strong.get(i, weak.get(i, 0))
        for i in weak_all or ():
            tier.setdefault(i, 2 if i in strong_all else 3)
        best = sorted(tier, key=lambda i: (tier[i], self.order[i], length.get(i, 0), self.codes[i]))
        return [(tier[i], self.codes[i]) for i in best]

    def search(self, query, keep=None, limit=None):
        """Matching codes, best first. keep(code) can drop rows before the limit."""
        found = [code for _, code in self.ranked(query) if keep is None or keep(code)]
        return found if limit is None else found[:limit]

    def lookup(self, query):
        """The one code a query names exactly, or None."""
        i = self.exact.get(code_key(query))
        return None if i is None else self.codes[i]


class Choices:
    """A short list (professors, majors, quarters) ranked like web/app/search.ts ChoiceIndex.

    rows are (value, label, detail, keys). Best first:
      0. the label or a key is exactly the query
      1. the label starts with it
      2. every word starts a word of the label
      3. every word is inside the label
      4. every word starts a word of the label, detail or keys
      5. every word is inside any of them
    Ties keep the list's order.
    """

    def __init__(self, rows):
        def squash(text):
            return _STRIP.sub("", fold(text))

        self.rows = []
        for value, label, detail, keys in rows:
            extra = [detail or "", *(keys or [])]
            label_words = words(label)
            self.rows.append((value, squash(label), label_words,
                              [k for k in map(squash, extra) if k],
                              label_words + [w for text in extra for w in words(text)]))

    @staticmethod
    def _tier(row, q, asked):
        _, compact, label_words, keys, all_words = row
        if compact == q or q in keys:
            return 0
        if compact.startswith(q):
            return 1
        if not asked:
            return -1
        for tier, have, inside in ((2, label_words, False), (3, label_words, True),
                                   (4, all_words, False), (5, all_words, True)):
            if all(any((w in x) if inside else x.startswith(w) for x in have) for w in asked):
                return tier
        return -1

    def ranked(self, query):
        q = _STRIP.sub("", fold(query))
        if not q:
            return [(row[0], 0) for row in self.rows]
        asked = words(query)
        found = [(self._tier(row, q, asked), i, row[0]) for i, row in enumerate(self.rows)]
        return [(value, tier) for tier, _, value in sorted(f for f in found if f[0] >= 0)]

    def search(self, query, limit=None):
        found = [value for value, _ in self.ranked(query)]
        return found if limit is None else found[:limit]
