"""Field tokenisation and term weighting for indexed documents."""

from __future__ import annotations

import math

from .config import merge_config
from .textnorm import tokenize


def field_tokens(record, config=None):
    cfg = merge_config(config)
    stopwords = cfg["stopwords"]
    tag_tokens = []
    for tag in record.get("tags", []):
        tag_tokens.extend(tokenize(tag, stopwords))
    return {
        "title": tokenize(record.get("title", ""), stopwords),
        "tags": tag_tokens,
        "body": tokenize(record.get("body", ""), stopwords),
    }


def term_weights(record, config=None, synonyms=None):
    tokens_by_field = field_tokens(record, config)
    weights = {}
    for field, tokens in tokens_by_field.items():
        for token in tokens:
            weights[token] = weights.get(token, 0.0) + 1.0
    return {term: round(weight, 6) for term, weight in sorted(weights.items())}


def compute_idf(documents):
    total = len(documents)
    if total == 0:
        return {}
    frequencies = {}
    for record in documents.values():
        for term in record.get("term_weights", {}):
            frequencies[term] = frequencies.get(term, 0) + 1
    return {
        term: round(math.log(total / count), 6)
        for term, count in sorted(frequencies.items())
    }
