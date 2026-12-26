"""Query preprocessing and the tokenizer shared by BM25 indexing and querying."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.core.errors import InvalidInputError
from app.ingestion.cleaning import collapse_spaces, normalize_characters

# Bump when tokenization changes, so persisted BM25 data is rebuilt instead of mixed.
TOKENIZER_VERSION = 3

# A token may contain joiners between alphanumerics: "tls-1.3", "max_conn", "10.0.0.1", "a/b".
# A trailing + or # is kept for names such as C++ and C#.
_TOKEN = re.compile(r"[^\W_]+(?:[._\-/:@'’][^\W_]+|_+[^\W_]+)*(?:\+\+|\#)?")
_PARTS = re.compile(r"[^\W_]+")

STOPWORDS = frozenset(
    """
    a about after all also am an and any are as at be because been before being between both but
    by can could did do does doing down during each few for from further had has have having he
    her here hers him his how i if in into is it its itself just me more most my no nor not now
    of off on once only or other our ours out over own same she should so some such than that
    the their theirs them then there these they this those through to too under until up very
    was we were what when where which while who whom why will with would you your yours
    """.split()  # noqa: SIM905
)
# Without accents, because they are removed before the comparison.
_FRENCH = frozenset(
    """
    au aux avec ce ces cet cette dans de des du elle elles en est et etait etaient etre il ils
    je la le les leur leurs lui ma mais mes meme moi mon ne nos notre nous ou par pas pour qu que
    quel quelle quelles quels qui quoi sa sans se ses soit sont sous sur ta te tes toi ton tu un une
    vos votre vous comment quand pourquoi combien ete avait avaient ont sera
    """.split()  # noqa: SIM905
)


# Spellings that mean the same. PDFs often contain the non-breaking hyphen; Arabic writes vowels,
# the hamza, the final ya and the ta marbuta in some texts and leaves them out in others.
_SAME = str.maketrans(
    {
        "’": "'", "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-",
        "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "\u0640": None, "\u0670": None,
        **{chr(mark): None for mark in range(0x064B, 0x0660)},
    }
)  # fmt: skip
# "l'équipe" is the word "équipe". English contractions have no single letter before the mark.
_ELISION = re.compile(
    r"^(?:[cdjlmnst]|qu|jusqu|lorsqu|puisqu|quoiqu)'(?=[^\W\d_]{2})", re.IGNORECASE
)


def _one_spelling(text: str) -> str:
    # Vowel marks go first: NFKC would combine some of them with their letter.
    return unicodedata.normalize("NFKC", text.translate(_SAME)).translate(_SAME)


def fold(text: str) -> str:
    """The same text for everything that a reader considers equal, apart from accents."""
    return _one_spelling(text).lower()


_ARABIC_WORD = re.compile(r"[\u0621-\u064a]+")
_ARABIC = frozenset(
    fold(word)
    for word in """
    في من إلى على عن مع هذا هذه ذلك تلك التي الذي الذين ما ماذا متى أين كيف كم لماذا هل هو هي هم كان
    كانت يكون تكون قد لقد أن إن أنه أنها لا لم لن و أو ثم بين كل بعد قبل عند حتى إذا أي أيضا غير بعض
    منذ خلال حيث لكن أما بها به لها له فيها فيه منها منه عليها عليه
    """.split()  # noqa: SIM905
)
_ARABIC_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و")
_ARABIC_ENDINGS = ("ها", "ان", "ات", "ون", "ين", "يه", "ه", "ي")


def stem_arabic(token: str) -> str:
    """The light10 stemmer of Larkey, Ballesteros and Connell: removes the article with the
    prepositions written onto it and common endings, and leaves the pattern of the word alone."""
    for prefix in _ARABIC_PREFIXES:
        shortest = 3 if prefix == "و" else 2  # "و" is often the first letter of the word itself
        if token.startswith(prefix) and len(token) - len(prefix) >= shortest:
            token = token[len(prefix) :]
            break
    for ending in _ARABIC_ENDINGS:
        if token.endswith(ending) and len(token) - len(ending) >= 2:
            token = token[: -len(ending)]
    return token


def _without_accents(token: str) -> str:
    if token.isascii():
        return token
    letters = unicodedata.normalize("NFD", token)
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def stem(token: str) -> str:
    """Harman's S-stemmer: folds plurals only.

    Aggressive stemmers conflate technical words ("indexing"/"index" but also
    "university"/"universe"); this one keeps exact-term search exact.
    """
    if len(token) <= 3 or not token.isalpha():
        return token
    if token.endswith("ies") and not token.endswith(("eies", "aies")):
        return token[:-3] + "y"
    if token.endswith("es") and not token.endswith(("aes", "ees", "oes", "ses", "xes", "hes")):
        return token[:-1]
    if token.endswith(("sses", "xes", "ches", "shes")):
        return token[:-2]
    if token.endswith("s") and not token.endswith(("us", "ss", "is")):
        return token[:-1]
    if token.endswith(("che", "she", "xe", "sse")):
        return token[:-1]  # "cache" has to meet "caches", which lost its "es" above
    return token


def _keyword(word: str) -> str | None:
    """What is indexed for one word, or None if it says nothing about the content."""
    token = word.lower()
    if _ARABIC_WORD.fullmatch(token):
        return None if token in _ARABIC else stem_arabic(token)
    token = _without_accents(token)
    if token in STOPWORDS:
        return None
    if token in _FRENCH and not (len(word) > 1 and word.isupper()):  # "DES" is a cipher
        return None
    if len(token) > 4 and token.isalpha():  # French plurals; "s" is handled with the English ones
        if token.endswith(("eaux", "eux")):
            return token[:-1]
        if token.endswith("aux"):
            return token[:-3] + "al"
    return stem(token)


def tokenize(text: str) -> list[str]:
    """Lowercase tokens without stopwords.

    Compound identifiers produce the whole token and its parts, so both "ERR-4012" and "4012"
    find a passage that contains "ERR-4012", with the exact form matching more terms.
    """
    tokens: list[str] = []
    for match in _TOKEN.finditer(_one_spelling(text)):
        word = _ELISION.sub("", match.group().removesuffix("'s").removesuffix("'S"))
        parts = _PARTS.findall(word)
        if len(parts) > 1 and "'" not in word:
            tokens.append(_without_accents(word.lower()))
            tokens.extend(k for part in parts if len(part) > 1 and (k := _keyword(part)))
        elif keyword := _keyword(word):
            tokens.append(keyword)
    return tokens


@dataclass(slots=True, frozen=True)
class ProcessedQuery:
    text: str
    tokens: list[str]


def preprocess_query(query: str) -> ProcessedQuery:
    text = collapse_spaces(unicodedata.normalize("NFC", normalize_characters(query)))
    if not text:
        raise InvalidInputError("The query is empty.")
    # A query made only of stopwords ("what is it") has no keywords; BM25 then returns nothing.
    return ProcessedQuery(text, list(dict.fromkeys(tokenize(text))))
