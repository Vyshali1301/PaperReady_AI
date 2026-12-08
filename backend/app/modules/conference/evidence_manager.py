import hashlib
import json
from typing import Any

from app.modules.nlp.text_utils import normalize_whitespace


def compute_value_fingerprint(normalized_value: dict[str, Any] | None, raw_text: str) -> str:
    """Compute a deterministic SHA-256 fingerprint for deduplicating current requirements."""
    if normalized_value is not None:
        canonical = json.dumps(normalized_value, sort_keys=True, ensure_ascii=True)
    else:
        canonical = normalize_whitespace(raw_text).lower()
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def consolidate_and_detect_conflicts(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Deduplicate extracted requirements by (category, requirement_key, value_fingerprint),
    preserve all supporting evidence excerpts, and mark conflicting values as CONFLICTING.
    """
    grouped_by_fp: dict[tuple[str, str, str], dict[str, Any]] = {}
    fingerprints_per_key: dict[tuple[str, str], set[str]] = {}

    for item in candidates:
        category = item["category"]
        req_key = item["requirement_key"]
        fp = compute_value_fingerprint(item.get("normalized_value"), item["raw_text"])

        fingerprints_per_key.setdefault((category, req_key), set()).add(fp)
        ev_record = {
            "source_url": item["source_url"],
            "source_page_title": item.get("source_page_title"),
            "retrieved_at": item["retrieved_at"],
            "supporting_excerpt": item["supporting_excerpt"],
            "extraction_method": item["extraction_method"],
            "notes": item.get("notes"),
        }

        group_key = (category, req_key, fp)
        if group_key not in grouped_by_fp:
            grouped_by_fp[group_key] = {
                "category": category,
                "requirement_key": req_key,
                "raw_text": item["raw_text"],
                "normalized_value": item.get("normalized_value"),
                "value_fingerprint": fp,
                "unit": item.get("unit"),
                "conditions": item.get("conditions"),
                "verification_status": item["verification_status"],
                "evidence_items": [ev_record],
            }
        else:
            existing = grouped_by_fp[group_key]
            # Avoid duplicate identical evidence from the same URL & excerpt
            if not any(
                e["source_url"] == ev_record["source_url"]
                and e["supporting_excerpt"] == ev_record["supporting_excerpt"]
                for e in existing["evidence_items"]
            ):
                existing["evidence_items"].append(ev_record)

    consolidated = list(grouped_by_fp.values())
    for req in consolidated:
        fps = fingerprints_per_key[(req["category"], req["requirement_key"])]
        if len(fps) > 1:
            req["verification_status"] = "CONFLICTING"

    return consolidated


def compute_changes_summary(
    previous_items: list[dict[str, Any]],
    new_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute a structured diff between previous current requirements and new requirements."""
    prev_map: dict[tuple[str, str], set[str]] = {}
    for p in previous_items:
        prev_map.setdefault((p["category"], p["requirement_key"]), set()).add(p["value_fingerprint"])

    new_map: dict[tuple[str, str], set[str]] = {}
    new_conflicting: list[str] = []
    for n in new_items:
        k = (n["category"], n["requirement_key"])
        new_map.setdefault(k, set()).add(n["value_fingerprint"])
        if n["verification_status"] == "CONFLICTING":
            label = f"{n['category']}.{n['requirement_key']}"
            if label not in new_conflicting:
                new_conflicting.append(label)

    added = [f"{c}.{k}" for (c, k) in new_map if (c, k) not in prev_map]
    removed = [f"{c}.{k}" for (c, k) in prev_map if (c, k) not in new_map]
    updated = [
        f"{c}.{k}"
        for (c, k) in new_map
        if (c, k) in prev_map and new_map[(c, k)] != prev_map[(c, k)]
    ]
    unchanged_count = sum(
        1 for (c, k) in new_map if (c, k) in prev_map and new_map[(c, k)] == prev_map[(c, k)]
    )

    return {
        "added": sorted(added),
        "removed": sorted(removed),
        "updated": sorted(updated),
        "newly_conflicting": sorted(new_conflicting),
        "unchanged_count": unchanged_count,
    }
