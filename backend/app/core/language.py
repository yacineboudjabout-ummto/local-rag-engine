"""Recognises the language of a short text from its script and its most common words.

A statistical detector would need another dependency and guesses on short questions. Here only
two things depend on the answer: the wording of a refusal and whether an English-only reranker
may judge the question. So "unknown" is a useful answer and guessing is not.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

# Function words that identify a language. Words shared between languages are left out, because
# they would decide nothing: "on", "me", "die", "a".
_WORDS: dict[str, frozenset[str]] = {
    "en": frozenset(
        [
            "the",
            "of",
            "and",
            "is",
            "are",
            "was",
            "were",
            "how",
            "what",
            "when",
            "where",
            "which",
            "who",
            "why",
            "does",
            "did",
            "do",
            "can",
            "could",
            "should",
            "would",
            "with",
            "from",
            "for",
            "this",
            "that",
            "these",
            "those",
            "have",
            "has",
            "had",
            "not",
            "it",
            "its",
            "my",
            "your",
            "our",
            "their",
            "there",
            "they",
            "we",
            "you",
            "if",
            "to",
            "by",
            "be",
            "been",
            "will",
            "about",
        ]
    ),
    "fr": frozenset(
        [
            "le",
            "la",
            "les",
            "des",
            "du",
            "une",
            "un",
            "et",
            "est",
            "sont",
            "était",
            "étaient",
            "comment",
            "quand",
            "où",
            "quel",
            "quelle",
            "quels",
            "quelles",
            "qui",
            "que",
            "quoi",
            "pourquoi",
            "avec",
            "pour",
            "dans",
            "par",
            "sur",
            "ce",
            "cette",
            "ces",
            "cet",
            "ont",
            "pas",
            "ne",
            "il",
            "elle",
            "ils",
            "elles",
            "nous",
            "vous",
            "leur",
            "leurs",
            "mon",
            "ton",
            "notre",
            "votre",
            "combien",
            "faut",
            "doit",
            "peut",
            "au",
            "aux",
            "plus",
            "sans",
            "sous",
            "être",
            "avoir",
            "fait",
            "après",
            "avant",
        ]
    ),
}
# Only to recognise that a question is neither English nor French.
_OTHER = frozenset(
    [
        "der",
        "das",
        "und",
        "ist",
        "sind",
        "wie",
        "wird",
        "werden",
        "nicht",
        "mit",
        "für",
        "auf",
        "ein",
        "eine",
        "wann",
        "warum",
        "welche",
        "wer",
        "lange",
        "el",
        "los",
        "las",
        "una",
        "es",
        "son",
        "cómo",
        "cuándo",
        "cuánto",
        "dónde",
        "qué",
        "quién",
        "por",
        "para",
        "con",
        "está",
        "están",
        "del",
        "il",
        "gli",
        "della",
        "sono",
        "quando",
        "perché",
        "quanto",
        "che",
        "di",
        "os",
        "uma",
        "são",
        "como",
        "não",
        "com",
        "quanto",
        "onde",
        "het",
        "een",
        "zijn",
        "hoe",
        "wat",
        "waarom",
        "welke",
        "niet",
        "van",
    ]
)
_WORD = re.compile(r"[^\W\d_]+")
_ELISION = re.compile(r"\b(?:[cdjlmnst]|qu|jusqu|lorsqu|puisqu)['’](?=[^\W\d_])", re.IGNORECASE)


@lru_cache(maxsize=4096)
def detect_language(text: str) -> str | None:
    """ "en", "fr", "ar", "other", or None if the text does not say."""
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return None
    arabic = sum("\u0600" <= char <= "\u06ff" or "\u0750" <= char <= "\u077f" for char in letters)
    latin = sum(unicodedata.name(char, "").startswith("LATIN") for char in letters)
    # A question in Arabic often contains Latin product names, hardly ever the other way round.
    if arabic * 3 >= len(letters):
        return "other" if re.search("[پچژگکیٹڈ]", text) else "ar"  # Persian and Urdu letters
    if latin * 2 < len(letters):
        return "other"

    words = _WORD.findall(_ELISION.sub(" ", text).lower())
    scores = {language: sum(w in known for w in words) for language, known in _WORDS.items()}
    if _ELISION.search(text):
        scores["fr"] += 1
    scores["other"] = sum(word in _OTHER for word in words)
    best = max(scores, key=lambda language: scores[language])
    if scores[best] == 0 or list(scores.values()).count(scores[best]) > 1:
        return None
    return best
