"""Do stopwords and light stemming for French and Arabic help keyword search?

Tokenizers are compared on the tuning half of a French and an Arabic set, then reported on the
other half, and on English SciFact to see that nothing is lost there.
"""

from __future__ import annotations

import re
import sys
import unicodedata

import numpy as np
from fusion import rrf
from rankings import Keywords, Tokenizer, dense, evaluate, mean, versus
from sets import load

import app.retrieval.text as current

FRENCH = frozenset(
    """au aux avec ce ces cet cette dans de des du elle elles en est et etait etaient etre il ils
    je la le les leur leurs lui ma mais mes meme moi mon ne nos notre nous ou par pas pour qu que
    quel quelle quelles quels qui quoi sa sans se ses soit sont sous sur ta te tes toi ton tu un une
    vos votre vous comment quand pourquoi combien ete avait avaient ont sera""".split()  # noqa: SIM905
)
ARABIC = frozenset(
    current.fold(word)
    for word in """في من إلى على عن مع هذا هذه ذلك تلك التي الذي الذين ما ماذا متى أين كيف كم لماذا
    هل هو هي هم كان كانت يكون تكون قد لقد أن إن أنه أنها لا لم لن و أو ثم بين كل بعد قبل عند حتى إذا
    أي أيضا غير بعض منذ خلال حيث لكن أما بها به لها له فيها فيه منها منه عليها عليه""".split()  # noqa: SIM905
)
_ARABIC = re.compile(r"^[\u0621-\u064a]+$")


def plain(token: str) -> str:
    """Without accents, for Latin letters only."""
    return "".join(c for c in unicodedata.normalize("NFD", token) if not unicodedata.combining(c))


def light_arabic(token: str) -> str:
    """Larkey's light10: the article with its prefixes, and common endings."""
    for prefix in ("وال", "بال", "كال", "فال", "لل", "ال", "و"):
        if token.startswith(prefix) and len(token) - len(prefix) >= (3 if prefix == "و" else 2):
            token = token[len(prefix) :]
            break
    for ending in ("ها", "ان", "ات", "ون", "ين", "يه", "ه", "ي"):
        if token.endswith(ending) and len(token) - len(ending) >= 2:
            token = token[: -len(ending)]
    return token


def light_latin(token: str) -> str:
    """The existing English plural rule, plus the two French plurals that it does not know."""
    if len(token) > 4 and token.isalpha():
        if token.endswith("eaux") or token.endswith("eux"):
            return token[:-1]
        if token.endswith("aux"):
            return token[:-3] + "al"
    return current.stem(token)


def tokenizer(*, stop=False, accents=False, latin=None, arabic=None) -> Tokenizer:
    stopwords = current.STOPWORDS | (FRENCH | ARABIC if stop else frozenset())

    def one(token: str) -> str:
        if _ARABIC.match(token):
            return arabic(token) if arabic else token
        return (latin or current.stem)(plain(token) if accents else token)

    def run(text: str) -> list[str]:
        tokens: list[str] = []
        for match in current._TOKEN.finditer(current.fold(text)):
            token = current._ELISION.sub("", match.group().removesuffix("'s"))
            parts = current._PARTS.findall(token)
            if len(parts) > 1 and "'" not in token:
                tokens.append(token)
                tokens.extend(one(p) for p in parts if plain(p) not in stopwords and len(p) > 1)
            elif (plain(token) if not _ARABIC.match(token) else token) not in stopwords:
                tokens.append(one(token))
        return tokens

    return run


def snowball(language: str):
    import snowballstemmer

    return snowballstemmer.stemmer(language).stemWord


def main() -> None:
    model = sys.argv[1] if len(sys.argv) > 1 else None
    variants: dict[str, dict[str, Tokenizer]] = {
        "piaf-fr": {
            "now": current.tokenize,
            "stopwords": tokenizer(stop=True),
            "stopwords, accents": tokenizer(stop=True, accents=True),
            "stopwords, accents, plurals": tokenizer(stop=True, accents=True, latin=light_latin),
            "stopwords, Snowball": tokenizer(stop=True, latin=snowball("french")),
        },
        "xquad-ar": {
            "now": current.tokenize,
            "stopwords": tokenizer(stop=True),
            "stopwords, light10": tokenizer(stop=True, arabic=light_arabic),
            "stopwords, Snowball": tokenizer(stop=True, arabic=snowball("arabic")),
        },
    }
    final = tokenizer(stop=True, accents=True, latin=light_latin, arabic=light_arabic)
    for name, options in variants.items():
        data = load(name)
        for half in ("tune", "report"):
            questions = getattr(data, half)
            semantic = dense(data, questions, model) if model else None
            scores, hybrid = {}, {}
            for label, tokens in {**options, "combined": final}.items():
                keywords = Keywords.build(data.passages, tokens)
                found = [keywords.search(q.text) for q in questions]
                scores[label] = evaluate(found, questions)
                if semantic:
                    merged = [rrf(a, b, 1.0) for a, b in zip(semantic, found, strict=True)]
                    hybrid[label] = evaluate(merged, questions)
            print(f"\n{name} {half} ({len(questions)})")
            for label in scores:
                print(
                    f"  {label:30}",
                    mean(scores[label]),
                    versus(scores[label], scores["now"])["mrr@10"],
                )
            if semantic:
                print("  dense", mean(evaluate(semantic, questions)))
                for label in hybrid:
                    print(
                        f"  hybrid {label:23}",
                        mean(hybrid[label]),
                        versus(hybrid[label], hybrid["now"])["mrr@10"],
                    )
    data = load("scifact")
    for half in ("tune", "report"):
        questions = getattr(data, half)
        scores = {}
        for label, tokens in {"now": current.tokenize, "combined": final}.items():
            keywords = Keywords.build(data.passages, tokens)
            scores[label] = evaluate([keywords.search(q.text) for q in questions], questions)
        print(
            f"\nscifact {half}",
            mean(scores["now"]),
            mean(scores["combined"]),
            versus(scores["combined"], scores["now"]),
        )


if __name__ == "__main__":
    np.set_printoptions(precision=3)
    main()
