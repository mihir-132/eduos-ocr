"""STAND-IN test runner for machines where the real `pytest` cannot be installed.

It understands only the small slice of pytest the tests in this repo use (plain test
functions, tmp_path, pytest.skip/fail/raises, mark.parametrize). It is NOT a replacement for
`python -m pytest`; use real pytest whenever you can. Results written by this runner are
labelled accordingly.
"""
import importlib
import inspect
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]


class Skipped(Exception):
    pass


class Failed(AssertionError):
    pass


def _skip(reason=""):
    raise Skipped(reason)


def _fail(msg=""):
    raise Failed(msg)


class _Raises:
    def __init__(self, exc):
        self.exc = exc

    def __enter__(self):
        return self

    def __exit__(self, et, ev, tb):
        if et is None:
            raise Failed(f"DID NOT RAISE {self.exc}")
        return issubclass(et, self.exc)


class _Mark:
    def parametrize(self, names, values):
        def deco(fn):
            fn._params = (names, values)
            return fn
        return deco


shim = types.ModuleType("pytest")
shim.skip, shim.fail, shim.raises, shim.mark = _skip, _fail, _Raises, _Mark()
shim.__shim__ = True
try:
    import pytest as _real  # noqa: F401
    print("Real pytest is installed - use `python -m pytest` instead.", file=sys.stderr)
    sys.exit(3)
except ImportError:
    sys.modules["pytest"] = shim


def cases(fn):
    if hasattr(fn, "_params"):
        names, values = fn._params
        for v in values:
            yield f"[{v}]", {names: v}
    else:
        yield "", {}


def main():
    results, t0 = [], time.time()
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        mod = importlib.import_module(path.stem)
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if not name.startswith("test_") or fn.__module__ != mod.__name__:
                continue
            for suffix, kwargs in cases(fn):
                node = f"tests/{path.name}::{name}{suffix}"
                with tempfile.TemporaryDirectory() as tmp:
                    if "tmp_path" in inspect.signature(fn).parameters:
                        kwargs = {**kwargs, "tmp_path": Path(tmp)}
                    try:
                        fn(**kwargs)
                        results.append(("PASSED", node, ""))
                    except Skipped as exc:
                        results.append(("SKIPPED", node, str(exc)))
                    except BaseException:  # noqa: BLE001
                        results.append(("FAILED", node, traceback.format_exc(limit=4)))
    lines = ["RUNNER: scripts/run_tests_without_pytest.py (stand-in; real pytest was NOT used)", ""]
    for status, node, info in results:
        lines.append(f"{status:8} {node}" + (f"  -- {info.splitlines()[-1]}" if info and status != "FAILED" else ""))
    for status, node, info in results:
        if status == "FAILED":
            lines += ["", "=" * 20 + f" FAILURE: {node}", info]
    counts = {s: sum(1 for r in results if r[0] == s) for s in ("PASSED", "FAILED", "SKIPPED")}
    lines += ["", f"{counts['PASSED']} passed, {counts['FAILED']} failed, {counts['SKIPPED']} skipped "
                  f"in {time.time() - t0:.1f}s"]
    out = "\n".join(lines)
    print(out)
    outdir = ROOT / "test_results"
    outdir.mkdir(exist_ok=True)
    (outdir / "standin_runner_results.txt").write_text(out + "\n", encoding="utf-8")
    return 1 if counts["FAILED"] else 0


if __name__ == "__main__":
    sys.exit(main())
