"""Text normalisation primitives for identifiers and catalogue copy."""

from __future__ import annotations

import unicodedata


def fold_text(text):
    decomposed = unicodedata.normalize("NFKD", str(text))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def canonical_id(raw):
    if not isinstance(raw, str):
        return ""
    return raw.strip().lower()


def stem(token):
    return token


def tokenize(text, stopwords=()):
    if not isinstance(text, str):
        return []
    return text.lower().split()


def phrase_text(text):
    return " ".join(fold_text(text).lower().split())
