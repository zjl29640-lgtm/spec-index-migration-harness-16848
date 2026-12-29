#!/usr/bin/env python3
"""Semantic mutants of the reference module, each run against the suite."""

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]

MUTANTS = [
    ("stem_ing_threshold", 'if len(token) > 5 and token.endswith("ing"):', 'if len(token) > 9 and token.endswith("ing"):'),
    ("stem_ed_threshold", 'if len(token) > 4 and token.endswith("ed"):', 'if len(token) > 8 and token.endswith("ed"):'),
    ("stem_es_threshold", 'if len(token) > 4 and token.endswith("es"):', 'if len(token) > 8 and token.endswith("es"):'),
    ("stem_s_guard", 'if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):', 'if len(token) > 3 and token.endswith("s"):'),
    ("canonical_lowercase", "folded = _fold(raw).strip().lower()", "folded = _fold(raw).strip()"),
    ("canonical_separators", 'hyphenated = SEPARATOR_RE.sub("-", folded)', "hyphenated = folded"),
    ("stopwords_ignored", "return [stem(tok) for tok in raw_tokens if tok not in blocked]", "return [stem(tok) for tok in raw_tokens]"),
    ("accent_folding_off", 'decomposed = unicodedata.normalize("NFKD", str(text))', "decomposed = str(text)"),
    ("deleted_rows_kept", 'if row.get("deleted"):', "if False and row.get(\"deleted\"):"),
    ("malformed_rows_kept", "if not doc_id or (not title.strip() and not body.strip()):", "if not doc_id and False:"),
    ("dedupe_oldest_wins", "if rank <= winners[doc_id][0]:", "if rank >= winners[doc_id][0]:"),
    ("duplicate_not_counted", 'dropped["duplicate"] += 1', "dropped[\"duplicate\"] += 0"),
    ("popularity_not_clamped", "clamped = max(0.0, number)", "clamped = number"),
    ("synonym_weight_full", "expanded[other] = expanded.get(other, 0.0) + synonym_weight * weight", "expanded[other] = expanded.get(other, 0.0) + weight"),
    ("field_boost_flat", "boost = float(cfg[\"field_boosts\"].get(field, 1.0))", "boost = 1.0"),
    ("idf_inverted", "term: round(math.log(1 + total / count), 6)", "term: round(math.log(1 + count / total), 6)"),
    ("shard_modulo_off_by_one", '"shard": int(shard_seed, 16) % int(cfg["shard_count"]),', '"shard": int(shard_seed, 16) % (int(cfg["shard_count"]) + 1),'),
    ("checksum_unsorted", 'json.dumps(checksum_payload, sort_keys=True, separators=(",", ":"))', 'json.dumps(list(reversed(checksum_payload)), sort_keys=True, separators=(",", ":"))'),
    ("phrase_bonus_dropped", 'score += float(cfg["phrase_bonus"])', "score += 0.0"),
    ("popularity_signal_dropped", 'score += float(cfg["popularity_weight"]) * math.log1p(min(popularity, cap))', "score += 0.0"),
    ("popularity_cap_ignored", "math.log1p(min(popularity, cap))", "math.log1p(popularity)"),
    ("recency_signal_dropped", 'score += float(cfg["recency_weight"]) * (0.5 ** (age_days / half_life))', "score += 0.0"),
    ("category_filter_inverted", 'if category is not None and record.get("category") != category:', 'if category is not None and record.get("category") == category:'),
    ("locale_filter_inverted", 'if locale is not None and record.get("locale") != locale:', 'if locale is not None and record.get("locale") == locale:'),
    ("sort_ascending", 'results.sort(key=lambda item: (-item["score"], -item["_pop"], item["id"]))', 'results.sort(key=lambda item: (item["score"], item["_pop"], item["id"]))'),
    ("pagination_offset_ignored", "page = results[offset:offset + limit]", "page = results[:limit]"),
    ("query_synonyms_dropped", "weighted[other] = max(weighted.get(other, 0.0), synonym_weight)", "weighted[other] = max(weighted.get(other, 0.0), 0.0)"),
    ("checkpoint_resume_skipped", 'if saved.get("input_sha256") == fingerprint and not saved.get("complete"):', 'if False and saved.get("input_sha256") == fingerprint and not saved.get("complete"):'),
    ("validation_overlap_inverted", 'overlaps.append(len(set(found_ids) & set(legacy)) / len(legacy))', 'overlaps.append(1 - len(set(found_ids) & set(legacy)) / len(legacy))'),
    ("rollback_always_false", "    shutil.copyfile(backup, output_path)\n    return True", "    return False"),
]


def main():
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        base = pathlib.Path(tmp) / "base"
        shutil.copytree(ROOT, base, ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.pyc"))
        subprocess.run(["patch", "-p1", "--silent", "-i", "solution/reference.patch"],
                       cwd=base, check=True)
        original = (base / "app/search_migration/migrate.py").read_text(encoding="utf-8")
        for name, needle, replacement in MUTANTS:
            if needle not in original:
                results.append({"mutant": name, "status": "anchor_missing"})
                print(f"{name}: anchor missing")
                continue
            target = base / "app/search_migration/migrate.py"
            target.write_text(original.replace(needle, replacement, 1), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                cwd=base, capture_output=True, text=True,
                env={"PATH": "/usr/bin:/bin", "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"})
            status = "detected" if run.returncode != 0 else "survived"
            results.append({"mutant": name, "status": status})
            print(f"{name}: {status}")
            target.write_text(original, encoding="utf-8")
    detected = sum(1 for item in results if item["status"] == "detected")
    report = {
        "mutants_total": len(results),
        "mutants_detected": detected,
        "detection_rate": round(detected / len(results), 6) if results else 0.0,
        "results": results,
    }
    out = ROOT / "eval_logs/mutation_report.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"mutation detection rate: {detected}/{len(results)} = {report['detection_rate']}")
    return 0 if report["detection_rate"] >= 0.85 else 1


if __name__ == "__main__":
    raise SystemExit(main())
