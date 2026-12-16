"""solidcraft-workshop.json: the SolidCraft Workshop listing (docs/workshop.md, plugin/workshop.py)."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

for name in ("hosts", "workshop"):
    spec = importlib.util.spec_from_file_location(name, ROOT / "plugin" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
workshop = sys.modules["workshop"]
hosts = sys.modules["hosts"]


def test_listing_keeps_the_workshop_rules_and_agrees_with_the_repository():
    assert workshop.problems(workshop.load()) == []


def test_listing_is_as_apply_writes_it(tmp_path, monkeypatch):
    """`workshop.py apply` changes nothing: version, SolidCraft version, asset and permissions are current."""
    out = tmp_path / "solidcraft-workshop.json"
    out.write_text(workshop.LISTING.read_text())
    monkeypatch.setattr(workshop.W, "listing", out)
    workshop.apply()
    assert out.read_text() == (ROOT / "solidcraft-workshop.json").read_text()


def test_listing_values():
    w = workshop.load()
    m = json.loads(workshop.MANIFEST.read_text())
    assert w["id"] == m["id"] == "shipshape"
    assert w["version"] == m["version"]
    assert w["min_app_version"] == hosts.load()[-1]["solidcraft"]
    assert [f for f in w["files"] if f["role"] == "package"] == [{"asset": f"shipshape-{m['version']}.zip", "role": "package"}]
    assert w["files"][1] == {"path": "docs/img/workshop-cover.png", "role": "image"}
    assert "files:read" in w["permissions"] and "files:write" in w["permissions"]
    assert not any("net" in p for p in w["permissions"])
    assert m["updates"] == {"github": "loganrf/shipshape"}


def test_cover_is_4_by_3():
    import struct

    head = (ROOT / "docs" / "img" / "workshop-cover.png").read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR"
    width, height = struct.unpack(">II", head[16:24])
    assert width * 3 == height * 4 and width >= 1200


def test_description_pictures_are_listed():
    """The Workshop shows a picture in the description only when the item lists it."""
    import re

    w = workshop.load()
    listed = {Path(f["path"]).name for f in w["files"] if f["role"] == "image" and "path" in f}
    text = (ROOT / w["description"]).read_text()
    used = {Path(p).name for p in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)}
    assert used and used <= listed


def test_checks_find_problems():
    good = workshop.load()
    for change, words in [
        (lambda w: w.update(cover="x.png"), "unknown fields"),
        (lambda w: w.update(version="0.0.1"), "plugin version"),
        (lambda w: w.update(min_app_version="0.1.0"), "newest host"),
        (lambda w: w.update(licence="GPL-3.0"), "licence of LICENSE"),
        (lambda w: w.update(summary="x"), "summary"),
        (lambda w: w["tags"].append("Not A Tag"), "tags"),
        (lambda w: w["permissions"].append("net:https"), "network"),
        (lambda w: w["files"].append({"path": "docs/img/cut-method.svg", "role": "image"}), "extension"),
        (lambda w: w["files"].append({"path": "docs/img/missing.png", "role": "image"}), "not in the repository"),
        (lambda w: w["files"].append({"asset": "second.zip", "role": "package"}), "exactly one package"),
        (lambda w: w.update(files=[f for f in w["files"] if f["role"] != "image"]), "no image"),
    ]:
        w = copy.deepcopy(good)
        change(w)
        found = workshop.problems(w)
        assert any(words in p for p in found), (words, found)


def test_release_check(tmp_path):
    """The release must have shipshape-<version>.zip, the package of the newest host."""
    w = workshop.load()
    assert workshop.release_problems(w, tmp_path) == [f"the release has no shipshape-{w['version']}.zip"]
    m = json.loads(workshop.MANIFEST.read_text())
    for host, ok in [(w["min_app_version"], True), (hosts.load()[0]["solidcraft"], False)]:
        m["min_host_version"] = host
        with zipfile.ZipFile(tmp_path / f"shipshape-{w['version']}.zip", "w") as z:
            z.writestr("shipshape/plugin.json", json.dumps(m))
        assert (workshop.release_problems(w, tmp_path) == []) == ok
