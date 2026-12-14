"""Measure synthetic booking classification and whole-scenario latency."""
import argparse
import json
from collections import Counter
from math import ceil
from time import perf_counter

from .replay import CASES, simulate


def benchmark(repeats: int) -> dict:
    if repeats < 1:
        raise ValueError("repeats must be positive")
    matrix = Counter()
    timings = []
    errors = 0
    for _ in range(repeats):
        for case in CASES:
            expected = {"ok": "verified", "offline": "unverified"}.get(case, "failed")
            start = perf_counter()
            actual, _, _ = simulate(case)
            timings.append((perf_counter() - start) * 1000)
            matrix[f"{expected} -> {actual}"] += 1
            errors += actual != expected
    return {"cases": len(timings), "expected -> actual": dict(matrix), "errors": errors,
            "scenario_p95_ms": round(sorted(timings)[ceil(.95 * len(timings)) - 1], 3)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=100)
    result = benchmark(parser.parse_args().repeats)
    print(json.dumps(result, indent=2))
    raise SystemExit(int(bool(result["errors"])))
