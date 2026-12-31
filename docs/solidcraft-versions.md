# SolidCraft versions

As of 31 Dec 2026 (Shipshape 0.8.1). Shipshape supports SolidCraft 0.68, 0.75 and 0.79.

SolidCraft makes a new release almost every day. Shipshape supports a small set of these
versions. For each supported version, the release has one plugin package.

## Rules

1. Shipshape supports at least one SolidCraft version from each of the last 3 weeks.
   A week starts on Monday (UTC). The release date is the PyPI date of the `solidcraft` package.
2. Shipshape supports at most 3 versions at a time. Thus there is one version for each week.
3. [plugin/hosts.json](../plugin/hosts.json) lists the supported versions, oldest first. All the
   build, test and release steps read this file. `python3 plugin/hosts.py check` checks rules 2
   and 3 and the file format. `tests/test_hosts.py` does the same checks in pytest.
4. The Python package (`pyproject.toml`) allows each supported version:
   `solidcraft>=<oldest minor>,<<newest minor + 1>`. `SOLIDCRAFT_VERSIONS` in
   `marinekit.cad` (also `shipshape.cad`) lists the same versions. The note near the top of the README names
   them. `tests/test_hosts.py` checks all three.

Rule 1 starts with 0.4.1. For 0.4.1 there are only 2 versions: 0.62 (week of 7 Dec) and 0.64
(week of 14 Dec). No version from the week of 30 Nov was tested, so that week has none.
`python3 plugin/hosts.py weeks` shows the weeks with a version and the weeks with none.

## Plugin packages

Since Shipshape 0.8.0 the code of `plugin/hosts.py`, `plugin/build.sh`, `plugin/package.sh` and
`plugin/workshop.py` is in marinekit (`marinekit.tools`, docs/marinekit.md). The commands are the
same; they need the marinekit package (`pip install -e '.[test]'` installs it).

`plugin/package.sh <version>` builds the package for one version of `hosts.json`:
`plugin/dist/shipshape-solidcraft-<major.minor>.zip`. `plugin/package.sh --all` builds all of
them. The packages are different in these two items:

- `min_host_version` in the package's `plugin.json` is the supported version. Thus SolidCraft
  refuses a package for a newer SolidCraft. Example: SolidCraft 0.62 refuses the 0.64 package.
  SolidCraft has no maximum version, so an older package installs on a newer SolidCraft.
- Cargo features. A version in `hosts.json` can name Cargo features (`"features": ["host-0-65"]`).
  `plugin/build.sh <version>` builds the component with them. Put code that only one SolidCraft
  needs behind such a feature. Declare the feature in `plugin/shipshape-src/Cargo.toml`.

No version needs a feature now. The packages for 0.65 to 0.68 had `host-0-65` until Shipshape 0.8.0
(see "Test results for 0.65" and "Test results for 0.75 and 0.79" below). The plugin WIT files
(`craft:plugin@0.2.0`, `craft:host@0.1.0`) are the same in 0.62.0, 0.63.0 and 0.64.0.

`plugin/package.sh` with no version makes `plugin/dist/shipshape.zip`, with the manifest as it
is in `plugin/shipshape/` (`min_host_version` is the oldest supported version).

The release (`.github/workflows/release.yml`) has one file for each version:
`shipshape-plugin-<version>-solidcraft-<major.minor>.zip`, and its SHA-256 sum. It also has
`shipshape-<version>.zip`, the package of the newest version, for the SolidCraft Workshop and
SolidCraft's update check ([workshop.md](workshop.md)). Install the
package for your SolidCraft version. If your version is between two supported versions, install
the package for the older one.

## Tests

`.github/workflows/test.yml` reads `hosts.json` and runs these jobs for each version:

- `tests (Python 3.10 and 3.13, SolidCraft <major.minor>)`: all of pytest, Gate 1 and Gate 2.
- `plugin (Rust component, SolidCraft <major.minor>)`: the package for that version, the
  plugin test cases (`solidcraft plugin test`), `solidcraft plugin check` of the package, and
  the plugin pytest files.

The job `tests (latest SolidCraft)` uses the newest SolidCraft on PyPI. It also builds the plugin,
with the Cargo features of the nearest supported version (`python3 plugin/hosts.py nearest
<version>`: the newest version of `hosts.json` that is not newer), and runs its test cases. A failure in this job does not stop the workflow. The workflow also runs
each Monday (05:17 UTC), so this job shows a new SolidCraft early.

The spike (`spike/`) is tested only with the newest version. Until 31 Dec 2026 this was the oldest
version (see "Test results for 0.75 and 0.79").

## Each week: add a version, remove a version

Do these steps each week, after the first SolidCraft release of the week:

1. Look at the job `tests (latest SolidCraft)` of the Monday run. If it fails, fix Shipshape
   first. If the fix is not the same for all versions, put it behind a Cargo feature (see above).
2. Add the new version to the end of `plugin/hosts.json`, with its PyPI release date.
3. If `hosts.json` now has 4 versions, remove the first (oldest) one.
4. In marinekit, change `SOLIDCRAFT_VERSIONS` in `src/marinekit/cad.py`, the `host` extra pin in
   its `pyproject.toml` and the matrix of its `.github/workflows/test.yml`. Then pin Shipshape to
   that marinekit. Change the `solidcraft` pin in `pyproject.toml` and the
   "Supported SolidCraft versions" note near the top of the README. Run
   `python3 plugin/workshop.py apply`: `min_app_version` in `solidcraft-workshop.json` is the
   newest version ([workshop.md](workshop.md)).
5. Remove the Cargo features and the code of a removed version.
6. Run `python3 plugin/hosts.py check` and `python -m pytest -q tests/test_hosts.py tests/test_workshop.py`.
7. Make a pull request. CI tests each version. Then make a patch release.

## Test results for 0.4.1

14 Dec 2026, headless `solidcraft-cli` on Linux x86_64:

| SolidCraft | Plugin test cases | `plugin check` | pytest |
| --- | --- | --- | --- |
| 0.62.0 | 32 of 32 pass | No problems | All pass (CI, Python 3.10 and 3.13) |
| 0.63.0 | 32 of 32 pass | No problems | Not run |
| 0.64.0 | 32 of 32 pass | No problems | All pass (CI, Python 3.10 and 3.13) |

Changes from 0.62.0 to 0.64.0 in SolidCraft's plugin guide (`docs/plugins.md`):

- A `ribbon` placement named Model now adds no button. Shipshape has no `ribbon` placement.
- A menu group can have `"-"` between two entry names, for a separator line. 0.62 refuses this,
  so do not use it while 0.62 is supported.

These items were not tested: the SolidCraft desktop app (only the headless CLI) and macOS or
Windows.

## Test results for 0.65

15 Dec 2026, headless `solidcraft-cli` on Linux x86_64. SolidCraft 0.65.0 came out on
15 Dec 2026 (PyPI), in the same week as 0.64.0. Rule 2 keeps one version for each week, so 0.65
replaces 0.64. A SolidCraft 0.64 user installs the 0.62 package (an older package installs on a
newer SolidCraft).

| SolidCraft | Plugin test cases | pytest |
| --- | --- | --- |
| 0.62.0 | 38 of 38 pass | CI |
| 0.65.0 | 38 of 38 pass | CI |

Problem found: with the 0.4.1 code, `stab-gz` on the 100 ft hull failed on 0.65 at 15° heel
(`tests/test_plugin.py::test_100ft_hull_gz`). `solid.split_body` refused the inclined
waterplane cut of the half hull that the plugin makes at x_ref first:
`BSplineCurve::trim: parameter 0 is outside the domain [7e-9, 28466]`. The same cut of the
whole hull works, and moving the plane by up to 1 mm or x_ref by 0.5 mm does not help. The
package for 0.65 is built with the Cargo feature `host-0-65`: its `stab-gz`, `kn-table` and
`damage-stability` cut the whole hull (`PRE_SPLIT` in `plugin/shipshape-src/src/stab.rs`).
The 0.62 package is not changed. When 0.62 leaves `hosts.json`, try the whole-hull cut on all
versions and remove the feature.

## Test results for 0.66

16 Dec 2026, headless `solidcraft-cli` on Linux x86_64. SolidCraft 0.66.0 came out on
16 Dec 2026 (PyPI), in the same week as 0.65.0. Rule 2 keeps one version for each week, so 0.66
replaces 0.65. A SolidCraft 0.65 user installs the 0.62 package.

| SolidCraft | Plugin test cases | pytest |
| --- | --- | --- |
| 0.62.0 | 43 of 43 pass | CI |
| 0.66.0 | 43 of 43 pass | CI |

0.66 still refuses the inclined waterplane cut of the half hull (the same `BSplineCurve::trim`
error as 0.65 on `tests/test_plugin.py::test_100ft_hull_gz`, without the feature). Thus the 0.66
package is also built with `host-0-65`. With the feature, the test passes.

`marinekit.cad.SOLIDCRAFT_VERSIONS` is in marinekit since Shipshape 0.8.0, so a change of the
supported versions also changes marinekit (the list, its `host` extra pin and its CI matrix).
`tests/test_hosts.py` fails if marinekit and `hosts.json` do not agree.

## Test results for 0.68

21 Dec 2026, headless `solidcraft-cli` on Linux x86_64. SolidCraft 0.67.0 and 0.67.1 (17 Dec)
and 0.68.0 (19 Dec) came out in the week of 14 Dec, after 0.66.0. Rule 2 keeps one version for
each week, so the newest, 0.68, replaces 0.66. A SolidCraft 0.66 or 0.67 user installs the 0.62
package. No version came out in the week of 21 Dec before 21 Dec 21:00 UTC. On 28 Dec, 0.62
(week of 7 Dec) leaves the window.

| SolidCraft | Plugin test cases | pytest |
| --- | --- | --- |
| 0.62.0 | CI | CI |
| 0.68.0 | 43 of 43 pass (scheduled CI of 21 Dec, job `tests (latest SolidCraft)`) | 376 pass, 1 skip (same job) |

0.68 still refuses the inclined waterplane cut of the half hull: without `host-0-65`,
`tests/test_plugin.py::test_100ft_hull_gz` fails with the same `BSplineCurve::trim` error as
0.65. Thus the 0.68 package is also built with `host-0-65`.

## Test results for 0.75 and 0.79

31 Dec 2026, headless `solidcraft-cli` on Linux x86_64. 0.75.0 (27 Dec) is the newest version of the
week of 21 Dec. 0.79.0 (31 Dec) is the newest version of the week of 28 Dec at that time. 0.62 (week
of 7 Dec) left the window on 28 Dec. A user of SolidCraft 0.62 to 0.67 stays on Shipshape 0.8.0, or
updates SolidCraft.

| SolidCraft | Plugin test cases | pytest |
| --- | --- | --- |
| 0.68.0 | CI | CI |
| 0.75.0 | 43 of 43 pass | CI |
| 0.79.0 | 43 of 43 pass | CI |

- **`host-0-65` is gone.** Only the 0.62 package cut the half hull in `stab-gz`, `kn-table` and
  `damage-stability`. All packages now cut the whole hull, as the packages for 0.65 to 0.68 did.
  `test_100ft_hull_gz` passes on 0.75 and 0.79.
- **The spike moves to the newest version.** The spike and `hydro-table` cut the hull at midship
  first. On the 100 ft hull, 0.68 and 0.75 refuse some upright cuts of these halves (the same
  `BSplineCurve::trim` error as 0.65). Thus 3 of the 9 spike tests fail on 0.68. 0.79 takes the cuts,
  and all 9 tests pass.
- **Known problem on 0.68 and 0.75:** `hydro-table` on the 100 ft hull stops with
  "solid.split_body failed" at a draft of 1.248 m. At 0.948 m and 1.0 m it gives a result, and 0.79
  gives a result at all three. If this occurs, change the draft by a few mm or update SolidCraft.
