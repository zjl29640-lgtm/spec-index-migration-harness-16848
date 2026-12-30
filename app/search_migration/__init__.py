"""Search index migration package for the v1 to v2 upgrade task.

The public contract functions are re-exported here. The service layer
wires the same functions to PostgreSQL persistence, Redis caching and
the HTTP adapter for the live compose stack.
"""

from .indexer import build_index
from .migration import migrate_file, rollback
from .ranking import search
from .service import IndexService, load_seed_documents, run_pipeline
from .textnorm import canonical_id, stem, tokenize
from .validation import validate_migration

__version__ = "3.0.0"

__all__ = [
    "IndexService",
    "build_index",
    "canonical_id",
    "load_seed_documents",
    "migrate_file",
    "rollback",
    "run_pipeline",
    "search",
    "stem",
    "tokenize",
    "validate_migration",
]
