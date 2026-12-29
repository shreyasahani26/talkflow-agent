"""Intent and sentiment detection: a small Naive Bayes classifier, no ML libraries."""
import json
import math
import re
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# Safety-critical phrases are rules, not probabilities: they must never be missed.
RULES = [
    ("opt_out", r"stop call|(do not|don't|dont|never) (call|contact)|remove (my|me)|take me off|unsubscribe"),
    ("robot", r"\b(robot|bot|ai|recording|machine)\b|(real|actual) (person|human)\?|are you (a )?(real|human)"),
    ("human", r"(talk|speak|transfer|connect|put me through).*(human|person|manager|agent)|give me a human"),
]
# A reply that opens with "yes" is a yes, unless it goes on to object or ask something
YES_START = r"^\W*(yes|yeah|yep|yup|sure|okay|ok|haan)\b"
YES_BUT = r"\b(but|not|no|busy|later|already|cost|price|expensive|how|who|what|why|email|mail|send|bye|goodbye|stop)\b"

POSITIVE = set("yes sure great good fine okay ok thanks thank lovely perfect excellent awesome useful interested definitely works happy".split())
NEGATIVE = set("no not never busy expensive costly bad stop angry annoying waste don't cant can't slow problem".split())


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z']+", text.lower().replace("’", "'"))
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


class IntentModel:
    def __init__(self, examples: dict[str, list[str]]):
        self.counts = {k: Counter(t for s in v for t in tokens(s)) for k, v in examples.items()}
        self.vocab = {t for c in self.counts.values() for t in c}

    def predict(self, text: str) -> tuple[str, float]:
        low = text.lower().replace("’", "'")
        for intent, pattern in RULES:
            if re.search(pattern, low):
                return intent, 1.0
        if re.search(YES_START, low) and not re.search(YES_BUT, low):
            return "affirm", 1.0
        toks = [t for t in tokens(text) if t in self.vocab]
        if not toks:
            return "detail", 0.0
        scores = {}
        for intent, c in self.counts.items():
            total = sum(c.values()) + 0.3 * len(self.vocab)
            scores[intent] = sum(math.log((c[t] + 0.3) / total) for t in toks)
        best = max(scores, key=scores.get)
        norm = sum(math.exp(v - scores[best]) for v in scores.values())
        return best, round(1 / norm, 3)


model = IntentModel(json.loads((DATA / "intents.json").read_text(encoding="utf-8")))


def sentiment(text: str) -> float:
    words = re.findall(r"[a-z']+", text.lower())
    pos = sum(w in POSITIVE for w in words)
    neg = sum(w in NEGATIVE for w in words)
    return 0.0 if pos + neg == 0 else round((pos - neg) / (pos + neg), 2)
