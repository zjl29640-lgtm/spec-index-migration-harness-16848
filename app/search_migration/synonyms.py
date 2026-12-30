"""Synonym group normalisation shared by indexing and querying.

Groups arrive either as a list of lists or as a dict mapping a term to
its alternatives. Both shapes become a mapping from each stemmed member
term to the sorted set of the other stemmed members, with hyphenated
members split into parts. The mapping is symmetric by construction.
Normalisation details: group members fold accents and lowercase before
stemming, hyphenated members contribute each part as its own term, and
duplicate members collapse. The resulting mapping is symmetric, so a
document indexed under one member is reachable from every other member
at query time. Dict input links each key with its alternatives and
the symmetric closure supplies the reverse direction.
"""

from __future__ import annotations

from .textnorm import fold_text, stem


def _member_terms(member):
    folded = fold_text(str(member)).lower()
    parts = [part for part in folded.replace("_", "-").split("-") if part]
    return [stem(part) for part in parts]


def normalize_synonyms(synonyms):
    """Return {term: {other terms}} for list or dict synonym input."""
    groups = []
    if not synonyms:
        return {}
    if isinstance(synonyms, dict):
        seen = set()
        for term, alternatives in synonyms.items():
            group = [term] + list(alternatives or [])
            key = frozenset(_member_terms(term))
            if key in seen:
                continue
            seen.add(key)
            groups.append(group)
            # A dict entry also links each alternative back to the term,
            # which the symmetric expansion below already guarantees.
    else:
        groups = [list(group or []) for group in synonyms]
    mapping = {}
    for group in groups:
        members = []
        for member in group:
            members.extend(_member_terms(member))
        unique = sorted(set(members))
        for term in unique:
            bucket = mapping.setdefault(term, set())
            bucket.update(other for other in unique if other != term)
    return {term: sorted(others) for term, others in sorted(mapping.items())}


def group_count(synonyms):
    mapping = normalize_synonyms(synonyms)
    return len(mapping)
