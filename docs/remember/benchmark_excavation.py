"""Reproducible synthetic in-process comparison; no vault, provider, or private data.

Run from repository root: python -m docs.remember.benchmark_excavation
"""
import gc
import json
import time
import tracemalloc

from app.remember.capture import canonical, prepare
from app.remember.discovery import classify, iterate, search, terms


class GeneratedRecords:
    """Generate normalized records in small batches, not a retained plaintext corpus."""
    def records(self):
        for batch in range(40):
            rows = [{"id": f"fixture-{batch}", "title": "Invented optical fixture", "messages": [
                {"id": str(i), "role": "user", "content":
                 f"What if synthetic optics fixture {batch}:{i}? " + ("z" * 4000)}
                for i in range(100)]}]
            normalized, _ = prepare(canonical(rows), "meta", "fixture", "generic")
            yield f"synthetic-{batch}", normalized


def legacy_rank(vault, query, limit):
    q = terms(query)
    result = []
    for item in iterate(vault):
        overlap = len(q & terms(item["text"] + " " + item["title"]))
        if not overlap:
            continue
        row = {k:v for k,v in item.items() if k not in ("text","title")}
        row.update(score=round(overlap / len(q),6), categories=classify(item["text"]),
                   implementation_status="unknown", ranking="lexical_clue_v1")
        result.append(row)
    return sorted(result,key=lambda r:(-r["score"],r["id"]))[:limit]


def measure(fn):
    gc.collect()
    tracemalloc.start()
    start = time.perf_counter()
    result = fn(GeneratedRecords(), "optics", 10)
    elapsed = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, {"peak_python_allocated_bytes":peak,"elapsed_seconds":round(elapsed,3)}


if __name__ == "__main__":
    old, old_stats = measure(legacy_rank)
    new, new_stats = measure(search)
    assert old == new, "ranking mismatch"
    print(json.dumps({"fixture_messages":4000,"approximate_text_chars_per_message":4040,
                      "identical_top_ten":True,"legacy_full_materialization":old_stats,
                      "bounded_top_k":new_stats},indent=2))
