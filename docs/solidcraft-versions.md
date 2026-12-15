# SolidCraft versions

As of 15 Dec 2026 (Shipshape 0.5.0). Shipshape supports SolidCraft 0.62 and 0.64.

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
   `src/shipshape/cad.py` lists the same versions. The note near the top of the README names
   them. `tests/test_hosts.py` checks all three.

Rule 1 starts with 0.4.1. For 0.4.1 there are only 2 versions: 0.62 (week of 7 Dec) and 0.64
(week of 14 Dec). No version from the week of 30 Nov was tested, so that week has none.
`python3 plugin/hosts.py weeks` shows the weeks with a version and the weeks with none.

## Plugin packages

`plugin/package.sh <version>` builds the package for one version of `hosts.json`:
`plugin/dist/shipshape-solidcraft-<major.minor>.zip`. `plugin/package.sh --all` builds all of
them. The packages are different in these two items:

- `min_host_version` in the package's `plugin.json` is the supported version. Thus SolidCraft
  refuses a package for a newer SolidCraft. Example: SolidCraft 0.62 refuses the 0.64 package.
  SolidCraft has no maximum version, so an older package installs on a newer SolidCraft.
- Cargo features. A version in `hosts.json` can name Cargo features (`"features": ["host-0-65"]`).
  `plugin/build.sh <version>` builds the component with them. Put code that only one SolidCraft
  needs behind such a feature. Declare the feature in `plugin/shipshape-src/Cargo.toml`.

In 0.4.1 no version needs a feature, so the two components are the same. The plugin WIT files
(`craft:plugin@0.2.0`, `craft:host@0.1.0`) are the same in 0.62.0, 0.63.0 and 0.64.0.

`plugin/package.sh` with no version makes `plugin/dist/shipshape.zip`, with the manifest as it
is in `plugin/shipshape/` (`min_host_version` is the oldest supported version).

The release (`.github/workflows/release.yml`) has one file for each version:
`shipshape-plugin-<version>-solidcraft-<major.minor>.zip`, and its SHA-256 sum. Install the
package for your SolidCraft version. If your version is between two supported versions, install
the package for the older one.

## Tests

`.github/workflows/test.yml` reads `hosts.json` and runs these jobs for each version:

- `tests (Python 3.10 and 3.13, SolidCraft <major.minor>)`: all of pytest, Gate 1 and Gate 2.
- `plugin (Rust component, SolidCraft <major.minor>)`: the package for that version, the
  plugin test cases (`solidcraft plugin test`), `solidcraft plugin check` of the package, and
  the plugin pytest files.

The job `tests (latest SolidCraft)` uses the newest SolidCraft on PyPI. It also builds the plugin
and runs its test cases. A failure in this job does not stop the workflow. The workflow also runs
each Monday (05:17 UTC), so this job shows a new SolidCraft early.

The spike (`spike/`) is tested only with the oldest version.

## Each week: add a version, remove a version

Do these steps each week, after the first SolidCraft release of the week:

1. Look at the job `tests (latest SolidCraft)` of the Monday run. If it fails, fix Shipshape
   first. If the fix is not the same for all versions, put it behind a Cargo feature (see above).
2. Add the new version to the end of `plugin/hosts.json`, with its PyPI release date.
3. If `hosts.json` now has 4 versions, remove the first (oldest) one.
4. Change the pin in `pyproject.toml`, `SOLIDCRAFT_VERSIONS` in `src/shipshape/cad.py`, and the
   "Supported SolidCraft versions" note near the top of the README.
5. Remove the Cargo features and the code of a removed version.
6. Run `python3 plugin/hosts.py check` and `python -m pytest -q tests/test_hosts.py`.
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
