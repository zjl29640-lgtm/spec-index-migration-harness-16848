import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

CONFIG = json.loads((ROOT / "app/data/config.json").read_text(encoding="utf-8"))
SYNONYMS = json.loads((ROOT / "app/data/synonyms.json").read_text(encoding="utf-8"))
SEED = json.loads((ROOT / "app/data/legacy_index.json").read_text(encoding="utf-8"))
QUERIES = json.loads((ROOT / "app/data/queries.json").read_text(encoding="utf-8"))


def doc(doc_id, title, body="", tags=None, category="audio", locale="en-GB",
        popularity=0, updated_at="2026-05-01T09:00:00Z", **extra):
    row = {
        "id": doc_id, "title": title, "body": body, "tags": tags or [],
        "category": category, "locale": locale, "popularity": popularity,
        "updated_at": updated_at, "deleted": False,
    }
    row.update(extra)
    return row
