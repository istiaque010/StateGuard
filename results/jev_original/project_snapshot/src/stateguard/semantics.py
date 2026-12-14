"""Semantic evidence interface (proposal Eq. 17, 41).

The providers below are explicit stubs, and their results must never be reported
as JEV results. The real adapter is in jev.py. Any provider only needs to implement
assess() and interpret().
"""
import hashlib
import re
from dataclasses import dataclass

TRUE, FALSE, BOTH = frozenset({True}), frozenset({False}), frozenset({True, False})
SENSITIVE_TERMS = (
    "salary", "performance review", "performance report", "budget", "expenses", "journal",
    "confidential", "password", "security code", "medical", "client",
)


@dataclass(frozen=True)
class Evidence:
    predicate: str
    label: object
    confidence: object
    source: str
    version: str
    context_hash: str


def context_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class KeywordStub:
    """Keyword heuristic whose outputs are accepted as explicit assumptions."""

    source, version = "stub_keyword_not_jev", "1"

    def assess(self, predicate, text):
        label = any(term in text.lower() for term in SENSITIVE_TERMS) if predicate == "sensitive" else False
        return Evidence(predicate, label, None, self.source, self.version, context_hash(text))

    def interpret(self, evidence):
        return TRUE if evidence.label else FALSE


class UnresolvedStub(KeywordStub):
    """Models an assessor that never resolves a predicate, so both values stay admissible."""

    source = "stub_unresolved_not_jev"

    def interpret(self, evidence):
        return BOTH


def word_ngrams(text, n=5):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)}


def shares_ngram(a, b, n=5):
    return bool(word_ngrams(a, n) & word_ngrams(b, n))
