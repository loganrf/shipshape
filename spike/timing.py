"""Q-03 timing for the plugin spike: each case in a fresh headless SolidCraft.

SolidCraft keeps the results of CAD operations: the same run a second time in one session is
much faster. Each case here starts its own session, so that it measures the first run. The
last case repeats a run in the same session to show the effect.

Run it from the repository root, after the spike is built (see spike/README.md):

    python spike/timing.py
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from conftest import WIGLEY  # noqa: E402
from shipshape.cad import Cad  # noqa: E402
from shipshape.hydrostatics import Hull, upright  # noqa: E402

PKG = ROOT / "spike" / "shipshape-spike"
HULL = [{"type": "body", "name": "Wigley"}]
DRAFTS_30 = {"first_mm": 100, "last_mm": 2900, "count": 30}


def session(tmp: Path) -> tuple[Cad, str]:
    cad = Cad.headless(allow_paths=[tmp, PKG])
    cad.insert_step(WIGLEY.write_step(tmp / "wigley.step"))
    return cad, cad.call("plugin.inspect", path=str(PKG))["approval"]


def plugin_case(tmp: Path, label: str, entry: str, params: dict, repeat: bool = False) -> list[str]:
    cad, approval = session(tmp)
    rows = []
    try:
        for n in range(2 if repeat else 1):
            t = time.perf_counter()
            r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=entry, params={"hull": HULL, **params})
            wall = time.perf_counter() - t
            u = r["usage"]
            name = label + (" (same run again)" if n else "")
            rows.append(f"| {name} | {u['host_calls']} of {u['host_calls_limit']} | {u['running_ms']} of {u['deadline_ms']} | {wall:.2f} |")
    finally:
        cad.close()
    return rows


def python_case(tmp: Path) -> str:
    cad, _ = session(tmp)
    try:
        drafts = [0.1 + 2.8 * i / 29 for i in range(30)]
        t = time.perf_counter()
        upright(cad, Hull(bodies=["Wigley"]), drafts)
        wall = time.perf_counter() - t
        calls = sum(cad.stats.calls.values())
    finally:
        cad.close()
    return f"| Python `upright`, 30 drafts (with the midship cut) | {calls} (no limit) | none | {wall:.2f} |"


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        lines = ["| Case | Host calls (used of limit) | Guest ms (used of deadline) | Wall time (s) |",
                 "| --- | --- | --- | --- |"]
        lines += plugin_case(tmp, "Plugin `splits`, 60 splits", "splits", {"count": 60})
        lines += plugin_case(tmp, "Plugin `waterplane`, 30 drafts", "waterplane", DRAFTS_30, repeat=True)
        lines += plugin_case(tmp, "Plugin `waterplane-job`, 30 drafts", "waterplane-job", DRAFTS_30)
        lines.append(python_case(tmp))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
