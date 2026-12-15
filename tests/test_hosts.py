"""plugin/hosts.json: the SolidCraft versions Shipshape supports (docs/solidcraft-versions.md)."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location("hosts", ROOT / "plugin" / "hosts.py")
hosts = importlib.util.module_from_spec(spec)
sys.modules["hosts"] = hosts
spec.loader.exec_module(hosts)


def h(version: str, released: str, **kw) -> dict:
    return {"solidcraft": version, "released": released, "features": [], **kw}


def test_hosts_json_keeps_the_rules():
    assert hosts.problems(hosts.load()) == []


def test_python_adapter_agrees_with_hosts_json():
    from shipshape.cad import SOLIDCRAFT_VERSIONS

    assert SOLIDCRAFT_VERSIONS == tuple(hosts.minor(x["solidcraft"]) for x in hosts.load())


def test_pyproject_allows_every_host():
    text = (ROOT / "pyproject.toml").read_text()
    m = re.search(r'"solidcraft>=(\d+)\.(\d+),<(\d+)\.(\d+)"', text)
    assert m, "pyproject.toml must pin solidcraft as >=A.B,<C.D"
    low, high = (int(m[1]), int(m[2])), (int(m[3]), int(m[4]))
    vs = [tuple(int(p) for p in hosts.minor(x["solidcraft"]).split(".")) for x in hosts.load()]
    assert low == vs[0], "the lowest allowed solidcraft must be the oldest host"
    assert high == (vs[-1][0], vs[-1][1] + 1), "the pin must stop after the newest host"


def test_cargo_has_the_host_features():
    cargo = (ROOT / "plugin" / "shipshape-src" / "Cargo.toml").read_text()
    section = cargo.split("[features]", 1)[1].split("\n[", 1)[0]
    declared = set(re.findall(r"^([a-z0-9_-]+)\s*=", section, re.M))
    for x in hosts.load():
        assert set(x["features"]) <= declared, x


def test_versions_agree():
    import json

    plugin = json.loads((ROOT / "plugin" / "shipshape" / "plugin.json").read_text())
    assert plugin["min_host_version"] == hosts.load()[0]["solidcraft"]
    py = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M)[1]
    cargo = re.search(r'^version = "([^"]+)"', (ROOT / "plugin/shipshape-src/Cargo.toml").read_text(), re.M)[1]
    from shipshape import __version__

    assert plugin["version"] == py == cargo == __version__


def test_rules():
    ok = [h("0.57.0", "2026-12-06"), h("0.62.0", "2026-12-12"), h("0.64.0", "2026-12-14")]
    assert hosts.problems(ok) == []
    assert "1 to 3 hosts" in hosts.problems([*ok, h("0.70.0", "2026-12-21")])[0]
    assert hosts.problems([]) != []
    # two from one week (Monday 7 Dec to Sunday 13 Dec 2026)
    assert "same week" in hosts.problems([h("0.62.0", "2026-12-12"), h("0.63.0", "2026-12-13")])[0]
    assert "oldest first" in hosts.problems([h("0.64.0", "2026-12-14"), h("0.62.0", "2026-12-12")])[0]
    assert "same minor" in hosts.problems([h("0.60.1", "2026-12-03"), h("0.60.2", "2026-12-10")])[0]
    assert "not a major.minor.patch" in hosts.problems([h("0.64", "2026-12-14")])[0]
    assert "unknown fields" in hosts.problems([h("0.64.0", "2026-12-14", max="x")])[0]


def test_weeks():
    import datetime as dt

    hs = [h("0.62.0", "2026-12-12"), h("0.64.0", "2026-12-14")]
    have, missing = hosts.weeks(hs, dt.date(2026, 12, 14))
    assert have == [dt.date(2026, 12, 7), dt.date(2026, 12, 14)]
    assert missing == [dt.date(2026, 11, 30)]


def test_readme_names_the_supported_versions():
    """The note near the top of the README must name the versions of hosts.json."""
    text = (ROOT / "README.md").read_text()
    m = re.search(r"\*\*Supported SolidCraft versions:\*\* ([0-9., and]+?) \(Shipshape ([0-9.]+)\)", text)
    assert m, "README.md must have the line '**Supported SolidCraft versions:** ... (Shipshape x.y.z)'"
    named = re.findall(r"\d+\.\d+", m[1])
    assert named == [hosts.minor(x["solidcraft"]) for x in hosts.load()]
    plugin = __import__("json").loads((ROOT / "plugin" / "shipshape" / "plugin.json").read_text())
    assert m[2] == plugin["version"]


def test_nearest_host(capsys):
    """`hosts.py nearest`: CI's "latest SolidCraft" job builds the plugin for this host."""
    vs = [x["solidcraft"] for x in hosts.load()]
    for given, want in [("0.0.1", vs[0]), (vs[-1], vs[-1]), ("99.0.0", vs[-1]), (vs[-1].rsplit(".", 1)[0], vs[-1])]:
        assert hosts.main(["nearest", given]) == 0
        assert capsys.readouterr().out.strip() == want, given
