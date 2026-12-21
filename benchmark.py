"""Run from the repo root with python3 benchmark.py. No seed, I/O or network."""
import math
import platform
from statistics import median
from time import perf_counter

from backend.solver import DEFAULT_NODES, solve


def fixture(n):
    """Every course has the same n distinct meeting slots. Exactly n! plans fit."""
    offerings = {}
    for i in range(n):
        course = f"TEST {i:02}"
        offerings[course] = []
        for j in range(n):
            start = 480 + 60 * (j // 3)
            offerings[course].append({
                "id": f"{j:02}",
                "meetings": [{"kind": "Lecture", "section": f"{j:02}", "days": [(j % 3) * 2],
                              "start": start, "end": start + 50, "location": "Fixture hall"}],
            })
    return list(offerings), offerings, [], {"later": 1, "gaps": 1, "days": 1}


def main():
    print(platform.python_implementation(), platform.python_version(), platform.platform())
    print(f"Median of five calls, one warmup, {DEFAULT_NODES:,} candidate limit, top 5 retained.")
    print("| Courses | Bundles/course | Combinations | Visited | Found | Median ms | Status |")
    print("|--:|--:|--:|--:|--:|--:|:--|")
    for n in range(3, 9):
        args = fixture(n)
        result = solve(*args)
        times = []
        for _ in range(5):
            start = perf_counter()
            trial = solve(*args)
            times.append(1000 * (perf_counter() - start))
            assert result == trial, "Results must be deterministic"
        if result["status"] == "complete":
            assert result["found"] == math.factorial(n)
        else:
            assert result["status"] == "partial" and result["visited"] == DEFAULT_NODES
        print(f"| {n} | {n} | {n**n:,} | {result['visited']:,} | {result['found']:,} | "
              f"{median(times):.3f} | {result['status']} |")


if __name__ == "__main__":
    main()
