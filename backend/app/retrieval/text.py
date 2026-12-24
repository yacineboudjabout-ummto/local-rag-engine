"""Query preprocessing and the tokenizer shared by BM25 indexing and querying."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.core.errors import InvalidInputError
from app.ingestion.cleaning import collapse_spaces, normalize_characters

# Bump when tokenization changes, so persisted BM25 data is rebuilt instead of mixed.
TOKENIZER_VERSION = 1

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


def tokenize(text: str) -> list[str]:
    """Lowercase tokens without stopwords.

    Compound identifiers produce the whole token and its parts, so both "ERR-4012" and "4012"
    find a passage that contains "ERR-4012", with the exact form matching more terms.
    """
    tokens: list[str] = []
    folded = unicodedata.normalize("NFKC", text).lower().replace("’", "'")
    for match in _TOKEN.finditer(folded):
        token = match.group().removesuffix("'s")
        parts = _PARTS.findall(token)
        if len(parts) > 1 and "'" not in token:
            tokens.append(token)
            tokens.extend(stem(part) for part in parts if part not in STOPWORDS and len(part) > 1)
        elif token not in STOPWORDS:
            tokens.append(stem(token))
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
