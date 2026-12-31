#!/usr/bin/env python3
"""Run the test suite; optionally report stdlib-trace line coverage.

Usage:
    python3 run_tests.py              # tests only
    python3 run_tests.py --coverage   # tests + line coverage of the package

Coverage method (standard library only): the suite runs under
``trace.Trace(count=1)``; executable lines per package module are taken
from compiled code objects (``co_lines``), and a line counts as covered
when trace recorded at least one execution.  Exclusions: ``tests/``,
``__main__.py`` (thin entry point) and this script.
"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DIR = os.path.join(ROOT, "aeolian_shield")


def run_suite() -> unittest.result.TestResult:
    loader = unittest.TestLoader()
    suite = loader.discover(os.path.join(ROOT, "tests"))
    runner = unittest.TextTestRunner(verbosity=1)
    return runner.run(suite)


def _executable_lines(path: str) -> set:
    with open(path, encoding="utf-8") as fh:
        code = compile(fh.read(), path, "exec")
    lines = set()
    stack = [code]
    while stack:
        current = stack.pop()
        for _, _, lineno in current.co_lines():
            if lineno is not None:
                lines.add(lineno)
        stack.extend(c for c in current.co_consts
                     if hasattr(c, "co_lines"))
    return lines


def coverage_report(counts: dict) -> float:
    total = covered = 0
    print("\nLine coverage (stdlib trace, package only):")
    for name in sorted(os.listdir(PACKAGE_DIR)):
        if not name.endswith(".py") or name == "__main__.py":
            continue
        path = os.path.join(PACKAGE_DIR, name)
        executable = _executable_lines(path)
        hit = {lineno for (filename, lineno), n in counts.items()
               if os.path.abspath(filename) == path and n > 0}
        covered_lines = executable & hit
        total += len(executable)
        covered += len(covered_lines)
        pct = 100.0 * len(covered_lines) / len(executable) \
            if executable else 100.0
        print(f"  {name:<20} {len(covered_lines):>4}/{len(executable):<4}"
              f" {pct:5.1f}%")
    overall = 100.0 * covered / total if total else 100.0
    print(f"  {'TOTAL':<20} {covered:>4}/{total:<4} {overall:5.1f}%")
    print("  Exclusions: tests/, aeolian_shield/__main__.py, run_tests.py")
    return overall


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    if "--coverage" in argv:
        import threading
        import trace
        # No ignoredirs: trace's directory matching also swallows some
        # package files; we filter to package modules when reporting.
        tracer = trace.Trace(count=1, trace=0)
        # Also trace worker threads (the API tests run a real HTTP server
        # in a thread; without this its handler lines look uncovered).
        threading.settrace(tracer.globaltrace)
        try:
            result = tracer.runfunc(run_suite)
        finally:
            threading.settrace(None)
        coverage_report(tracer.results().counts)
    else:
        result = run_suite()
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
