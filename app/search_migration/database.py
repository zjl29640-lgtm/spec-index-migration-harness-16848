"""PostgreSQL persistence through the real pg8000 DB-API driver.

When PGHOST is present every operation opens a pg8000.dbapi connection
to the live server, executes parameterised SQL inside a transaction and
closes cursor and connection in a finally block. Without PGHOST an
in memory store with the same interface serves local unit runs. The
schema itself is created by the single SQL file under db/init, which
the database container applies on first start.
Transaction discipline: one connection serves one operation. Document
upserts and the index run row commit together, so the runs table never
claims a checksum whose documents failed to land. A failed statement
rolls the whole batch back and the connection still closes through the
finally block. Reads use short lived connections as well, which keeps
the threaded HTTP server free of shared cursor state.
"""

from __future__ import annotations

import json
import time

try:
    import pg8000.dbapi
except ImportError:  # driver installed from requirements.lock in images
    pg8000 = None

from .config import Settings
from .errors import DependencyError

UPSERT_SQL = """
INSERT INTO documents (id, title, body, category, locale, popularity,
                       updated_at, shard, term_weights, field_tokens)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
ON CONFLICT (id) DO UPDATE SET
    title = EXCLUDED.title,
    body = EXCLUDED.body,
    category = EXCLUDED.category,
    locale = EXCLUDED.locale,
    popularity = EXCLUDED.popularity,
    updated_at = EXCLUDED.updated_at,
    shard = EXCLUDED.shard,
    term_weights = EXCLUDED.term_weights,
    field_tokens = EXCLUDED.field_tokens
"""

RUN_SQL = """
INSERT INTO index_runs (checksum, input_count, indexed_count, dropped)
VALUES (%s, %s, %s, %s::jsonb)
RETURNING id
"""


class DocumentStore:
    """Persist built index documents and index run manifests."""

    def __init__(self, settings=None):
        self.settings = settings or Settings()
        self._memory_documents = {}
        self._memory_runs = []

    @property
    def live(self):
        return bool(self.settings.pg_host)

    def _connect(self, attempts=1):
        if pg8000 is None:
            raise DependencyError("pg8000 driver is not installed")
        last_error = None
        for attempt in range(max(1, attempts)):
            try:
                return pg8000.dbapi.connect(
                    host=self.settings.pg_host,
                    port=self.settings.pg_port,
                    user=self.settings.pg_user,
                    password=self.settings.pg_password,
                    database=self.settings.pg_database,
                    timeout=5,
                )
            except Exception as exc:  # server may still be initialising
                last_error = exc
                if attempt + 1 < attempts:
                    time.sleep(1.0)
        raise DependencyError("cannot connect to PostgreSQL: %s" % last_error)

    def ping(self):
        if not self.live:
            return {"status": "memory", "documents": len(self._memory_documents)}
        connection = self._connect(attempts=15)
        try:
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT 1")
                row = cursor.fetchone()
            finally:
                cursor.close()
            return {"status": "ok" if row and row[0] == 1 else "error"}
        finally:
            connection.close()

    def persist_index(self, index):
        documents = index.get("documents", {})
        manifest = index.get("manifest", {})
        if not self.live:
            for doc_id, record in documents.items():
                self._memory_documents[doc_id] = dict(record)
            self._memory_runs.append(dict(manifest))
            return {"stored": len(documents), "run_id": len(self._memory_runs),
                    "backend": "memory"}
        connection = self._connect(attempts=15)
        try:
            cursor = connection.cursor()
            try:
                for doc_id in sorted(documents):
                    record = documents[doc_id]
                    cursor.execute(UPSERT_SQL, (
                        record["id"], record["title"], record["body"],
                        record["category"], record["locale"],
                        float(record["popularity"]), record["updated_at"],
                        int(record["shard"]),
                        json.dumps(record["term_weights"], sort_keys=True),
                        json.dumps(record["field_tokens"], sort_keys=True),
                    ))
                cursor.execute(RUN_SQL, (
                    manifest.get("checksum", ""),
                    int(manifest.get("input_count", 0)),
                    int(manifest.get("indexed_count", 0)),
                    json.dumps(manifest.get("dropped", {}), sort_keys=True),
                ))
                run_id = cursor.fetchone()[0]
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
            return {"stored": len(documents), "run_id": run_id,
                    "backend": "postgres"}
        finally:
            connection.close()

    def fetch_document(self, doc_id):
        if not self.live:
            record = self._memory_documents.get(doc_id)
            return dict(record) if record else None
        connection = self._connect()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT id, title, body, category, locale, popularity,"
                    " updated_at, shard, term_weights FROM documents"
                    " WHERE id = %s", (doc_id,))
                row = cursor.fetchone()
            finally:
                cursor.close()
            if row is None:
                return None
            keys = ("id", "title", "body", "category", "locale",
                    "popularity", "updated_at", "shard", "term_weights")
            record = dict(zip(keys, row))
            record["popularity"] = float(record["popularity"])
            record["updated_at"] = str(record["updated_at"])
            if isinstance(record["term_weights"], str):
                record["term_weights"] = json.loads(record["term_weights"])
            return record
        finally:
            connection.close()

    def schema_tables(self):
        """List the application tables visible to this connection."""
        if not self.live:
            return ["documents", "index_runs"]
        connection = self._connect()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT table_name FROM information_schema.tables"
                    " WHERE table_schema = 'public' ORDER BY table_name")
                return [row[0] for row in cursor.fetchall()]
            finally:
                cursor.close()
        finally:
            connection.close()

    def counts(self):
        if not self.live:
            return {"documents": len(self._memory_documents),
                    "runs": len(self._memory_runs), "backend": "memory"}
        connection = self._connect()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT count(*) FROM documents")
                documents = cursor.fetchone()[0]
                cursor.execute("SELECT count(*) FROM index_runs")
                runs = cursor.fetchone()[0]
            finally:
                cursor.close()
            return {"documents": int(documents), "runs": int(runs),
                    "backend": "postgres"}
        finally:
            connection.close()
