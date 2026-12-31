# The SolidCraft Workshop listing

As of 31 Dec 2026 (Shipshape 0.8.0, SolidCraft 0.68, 0.75 and 0.79).

The [SolidCraft Workshop](https://workshop.solidcraft.io) is the community catalog of SolidCraft
models and plugins. SolidCraft reads its signed index, and its **Open in SolidCraft** button
installs a plugin through the usual Install review. A plugin is listed from its public GitHub
repository. The rules are in the Workshop's publishing guide,
<https://workshop.solidcraft.io/docs/publishing.md> (the copy in
[tangency-labs/workshop-docs](https://github.com/tangency-labs/workshop-docs) can be older).

A new listing is **Unverified**: the Workshop checks it by machine only. **Community** needs a
review by the SolidCraft team. See <https://workshop.solidcraft.io/about>.

## The files

| File | What it is |
|---|---|
| [`solidcraft-workshop.json`](../solidcraft-workshop.json) | The listing. The Workshop reads it on the default branch, and the files at the release tag. |
| [`WORKSHOP.md`](../WORKSHOP.md) | The long description on the item page (`description`). Its pictures show only if `files` lists them. |
| [`docs/img/workshop-cover.png`](img/workshop-cover.png) | The cover (the first `image`), 1600 x 1200 (4:3). `python docs/img/make_workshop_cover.py` makes it from the sheet captures. |
| [`ATTRIBUTION.md`](../ATTRIBUTION.md) | Author, source and licence of each non-code file. |
| [`plugin/workshop.py`](../plugin/workshop.py) | `apply` writes the fields that come from other files; `check` checks the Workshop's rules and the agreement with the repository. |
| [`tests/test_workshop.py`](../tests/test_workshop.py) | Runs the checks in CI. |

## The requirements and how Shipshape meets them

| Workshop requirement | Shipshape |
|---|---|
| Public repository, not archived | `loganrf/shipshape` is public. |
| `solidcraft-workshop.json` at the root of the default branch, with no unknown fields | Yes. `workshop.py check` refuses unknown fields. |
| `id`, `name`, `kind`, `summary` (4 to 160 characters), `category`, at most 10 `tags` | `shipshape`, `Shipshape`, `plugin`, category `other` (no category fits naval architecture better). |
| `version` is `major.minor.patch` and the tag `v<version>` exists | `version` = `plugin.json` version (`workshop.py apply`). The release workflow makes the tag. |
| `licence` is on the list and agrees with the licence file | `MIT`, as `LICENSE`. |
| `min_app_version` | The newest SolidCraft in `plugin/hosts.json` (0.79.0), because the listed package is the package for that version. |
| `permissions`: `files:read`, `files:write`, `commands:<group>`; no network | From `plugin.json`: the `exports` folder (read and write) and the command families that the plugin calls. No network. |
| Exactly one `package` file, a `.zip`, a release asset with the sha256 that GitHub lists | The release asset `shipshape-<version>.zip` (see below). GitHub lists a digest for each asset. |
| At least one `image` (a plugin has no other cover); PNG, JPEG, GIF or WebP, not SVG, 10 MB or less, in the repository at the tag | The cover and 8 sheet captures, all PNG, under 0.3 MB each. |
| At most 20 files per version | 10. |
| `description` Markdown file, 200 KB or less | `WORKSHOP.md`. |

### One package for each version of the listing

The Workshop takes one package for each version. Shipshape makes one package for each supported
SolidCraft version ([solidcraft-versions.md](solidcraft-versions.md)), so the release has one more
file: `shipshape-<version>.zip`, a copy of the package for the newest supported version. The
listing names this file, and `min_app_version` is that SolidCraft version. On an older SolidCraft,
install the package for that version from the GitHub release.

The name `shipshape-<version>.zip` is also the name that SolidCraft's own update check takes
(`<id>.zip` or `<id>-<version>.zip`). With `"updates": {"github": "loganrf/shipshape"}` in
`plugin.json`, SolidCraft 0.49 and newer offers **Update to x.y.z** on the plugin's card when a
new release is out. On a SolidCraft older than the newest supported version, that update is
refused with "needs a newer SolidCraft"; install the package for your version from the release.

Test result (15 Dec 2026): the package built for 0.65 (with `host-0-65`) also passes all 43 plugin
test cases and all plugin pytest files (117 passed) on SolidCraft 0.62. Thus one package for all the supported versions is possible
later, but the per-version packages stay for now.

## List Shipshape (once)

This needs a person: the Workshop has no token API, and only the owner or an admin of the
repository can list it.

1. Make a release whose tag has `solidcraft-workshop.json`, `WORKSHOP.md` and the pictures, and
   whose assets have `shipshape-<version>.zip` (0.6.0 or newer).
2. On <https://workshop.solidcraft.io/publish>, sign in with GitHub (as `loganrf`).
3. Under **List from GitHub**, enter `loganrf/shipshape` and click **Check repository**. This runs
   every check and lists nothing.
4. If the check passes, agree to the Terms, confirm that you may share the work, and list it.

## Each release after that

1. Set the version (plugin/README.md, Releases) and run `python3 plugin/workshop.py apply`.
2. Merge, then push the tag `v<version>`. The release workflow checks the listing
   (`workshop.py check`) and the release files (`workshop.py check-release`), then makes the
   release with all its files in one step. Do not make the release by hand on GitHub: a release
   made by hand is published before the workflow attaches the files (about 2 to 3 minutes), and
   if the Workshop reads it in that time it shows "shipshape-<version>.zip is not an asset of the
   GitHub release" (this occurred for v0.7.0). If it occurs, click **Refresh from GitHub** after
   the release workflow is complete.
3. About every 30 minutes the Workshop reads the latest release and lists the new version. To do
   it at once, click **Refresh from GitHub** on the item page. A change of the pictures, summary or
   description with no new version also needs **Refresh from GitHub**.

## Other lists

[tharje/solidcraft-plugins](https://github.com/tharje/solidcraft-plugins) is a community list (not
from Tangency Labs). It lists a public repository that has a `plugin.json` with `id` and
`runtime`, and the GitHub topic `solidcraft-plugin`. It also lists every Workshop plugin. Shipshape
has `plugin/shipshape/plugin.json`; the topic is a repository setting.
