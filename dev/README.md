# Slurm-web Development Notes

## Setup Development Environment

Deploy emulated clusters with [FireHPC](https://github.com/rackslab/FireHPC)
from `dev/` directory of Slurm-web source tree:

```console
$ cd dev
$ firehpc deploy --db firehpc/db --cluster nova --os debian13 --custom firehpc/conf/nova
$ firehpc deploy --db firehpc/db --cluster zenith --os debian13 --custom firehpc/conf/zenith --users-from nova
$ firehpc deploy --db firehpc/db --cluster pulsar --os rocky10 --custom firehpc/conf/pulsar --users-from nova
$ firehpc deploy --db firehpc/db --cluster comet --os rocky9 --custom firehpc/conf/comet --users-from nova
$ firehpc deploy --db firehpc/db --cluster titan --os debian13 --custom firehpc/conf/titan --slurm-emulator --users-from nova
```

Each cluster covers a different set of Slurm versions, operating systems and
Slurm-web features:

| Cluster | Slurm (API) | OS | slurmrestd | Metrics | RacksDB | Highlights |
|---------|-------------|----|------------|---------|---------|------------|
| nova | 26.11 (0.0.46) | Debian 13 | JWT auto, TCP | ✓ | ✓ | typed + untyped GPUs, GPU shards, QOS preemption, gateway in subdirectory, extra user group policy, CEEMS (DCGM 4.8.4 flavor) |
| pulsar | 26.05 (0.0.45) | Rocky Linux 10 | JWT auto, Unix socket | ✓ | ✓ | mixed typed GPUs (H100 + H200), overlapping partitions, CEEMS (DCGM current flavor) |
| titan | 25.11 (0.0.44) | Debian 13 | JWT static, Unix socket | ✓ | ✓ | Slurm emulator with 500+ nodes, multiple racks, oversubscribed and drained partitions, no slurmdbd archive |
| zenith | 25.05 (0.0.43) | Debian 13 | JWT auto, TCP | ✓ | ✓ | untyped GPUs, GPU TRES limits in QOS, LDAP memberOf, extra user group policy, CEEMS (DCGM legacy flavor) |
| comet | 24.11 (0.0.42) | Rocky Linux 9 | local, Unix socket | ✗ | ✗ | typed GPUs, optional features disabled |

On nova, zenith and pulsar, the CEEMS exporter and a fake NVIDIA DCGM exporter
run on compute nodes for jobs metrics, with a different DCGM exporter flavor
on each cluster.

On all clusters, the first member of _physic_ group coordinates _physic_
account and its sub-accounts, and the first member of _optic_ group coordinates
_optic_ account. On nova and zenith, these users get `jobs-coord-view` and
`jobs-past-coord-view` permissions with the extra user group policy. Members of
the fourth group (_physic_) that are not in other policy groups are then allowed
on nova and zenith only, and denied on other clusters.

> [!NOTE]
> No cluster is deployed on Debian 14 _« forky »_ because hpck.it does not
> provide Slurm packages for this distribution: PMIx version available in Debian
> repositories is incompatible with Slurm (checked in November 2026).
>
> - Debian _forky_ provides PMIx `7.0.0~rc1-3`, _trixie_ provides `5.0.7-1`
>   ([sources.debian.org](https://sources.debian.org/src/pmix/)).
> - Slurm configure script only detects PMIx major versions 2 to 6 and fails
>   with `unable to locate pmix installation` when `--with-pmix` is given with
>   another version
>   ([`auxdir/x_ac_pmix.m4` in tag `slurm-26-11-0-1`](https://github.com/SchedMD/slurm/blob/slurm-26-11-0-1/auxdir/x_ac_pmix.m4)).
> - Debian hit the same build failure
>   ([bug #1149781](https://bugs.debian.org/1149781)) and its own `slurm-wlm`
>   package is built without PMIx since `26.05.5-1` in _forky_
>   ([changelog](https://sources.debian.org/src/slurm-wlm/26.05.5-1/debian/changelog/)).

FireHPC creates 10 fake users accounts that can be used to login on Slurm-web.
The first one is admin on all clusters. Run this command to view users generated
on a cluster:

```
$ firehpc status --cluster nova
```

Create a Python virtual environment on your personal host and load it:

```console
$ python -m venv ~/.venvs/slurmweb  # or any other path of your choice
$ source ~/.venvs/slurmweb/bin/activate
```

Install `sshtunnel` (required by `dev/setup-dev-environment`) and Slurm-web
(with all its dependencies) in this virtual environment:

```console
$ pip install sshtunnel
$ pip install -e .
$ pip install -e .[dev]
$ pip install -e .[agent]
```

Install `socat` on your host:

```console
$ sudo apt install socat
```

A Git clone of RacksDB close to Slurm-web source tree is required:

```
$ cd .. && git clone git@github.com:rackslab/RacksDB.git
```

Create all required SSH tunnels and launch backend applications (_agent_ and
_gateway_):

```console
$ dev/setup-dev-environment
```

The script runs `firehpc` commands locally to get clusters users and groups,
reaches cluster nodes with `firehpc ssh` and reads Redis passwords and Slurm JWT
keys in local FireHPC clusters state directory
(`~/.local/state/firehpc/clusters/` or `$XDG_STATE_HOME/firehpc/clusters/`).

## Frontend

In a second shell, launch the Vite dev server:

```console
$ cd frontend && npm ci
$ npm run dev
```

Open http://localhost:5173/ — Slurm-web should be up-and-running with five
clusters.

The dev server proxies `/config.json`, `/logo`, and `/favicon.ico` to the gateway
on port 5012. By default, `setup-dev-environment` sets `SLURMWEB_DEV_UI_SKIP_COPY`
on the gateway so `frontend/public` is served in place (no copy to a temporary
directory). Runtime configuration (authentication flags, API base URL, etc.)
comes from the backend rather than the static file in `frontend/public/config.json`.

Pass `--with-ui /path` to `setup-dev-environment` to serve a built frontend tree
from the gateway with the normal asset copy pipeline (required for `dist/` and
placeholder base path replacement).

### Branding themes

Optional green and orange development themes apply custom colors, logos, and
favicon through the gateway. These placeholder assets under `dev/branding/` are
not intended for production use. Pass `--branding-theme` when starting the
development environment:

```console
$ dev/setup-dev-environment --branding-theme green
```

Use `--branding-theme orange` for the orange variant. When the flag is omitted,
default Slurm-web branding applies.

| Theme | Fake brand | Main color |
|-------|------------|------------|
| `green` | Verdant Grid | `#3d853d` |
| `orange` | Amber Stack | `#c97428` |

Each theme directory (`dev/branding/green/`, `dev/branding/orange/`) contains
`logo_login.png`, `logo_login_dark.png`, `logo_horizontal.png`,
`logo_horizontal_dark.png`, and `favicon.ico`. Placeholder images use a
transparent PNG background, the monocolor leaf in
[`dev/branding/leaves.svg`](branding/leaves.svg) (recolored per theme), and the
fake brand name. Login logos use `color_main` / `color_light` for the leaf;
horizontal logos use `color_dark` on `bg-slurmweb` / `color_main` and
`color_light` on dark-mode `gray-700`. Login ~140×160 px, horizontal ~280×64 px,
favicon ICO.

Brand names, `logo_alt` text, and theme colors live in
[`dev/lib/devenv/branding.py`](lib/devenv/branding.py). Regenerate assets after
editing that file or replacing `leaves.svg`:

```console
$ dev/generate-branding-assets
```

The generator reads theme colors from `branding.py` and requires ImageMagick
(`convert`).

With `--branding-theme`, the gateway copies `frontend/public` and theme assets
into a `ui/` subdirectory of the development session temporary directory
(`SLURMWEB_DEV_UI_ASSETS_DIR`).

## Slurmrestd tests

Remote `slurmrestd` instances can be accessed through local sockets in `/tmp/`
directory. For example:

```console
$ curl --silent --unix-socket /tmp/slurmrestd-nova.socket  \
  http://slurm/slurm/v0.0.41/jobs
```

## Remote Installation

To access Slurm-web deployed in containers, create SSH SOCKS5 proxy on the host
running the clusters containers:

```console
$ ssh -D 2223 <host>
```

Setup your browser to use this SOCKS5 proxy with remote DNS resolution.

Slurm-web can be accessed on all clusters, eg.:

* http://admin.titan/
* http://admin.nova/slurm-web/
* http://admin.zenith/
* http://admin.pulsar/
* http://admin.comet/

## Additional tests

Testing QOS and reservations can be created, for example:

```console
$ sacctmgr create qos fulltest Flags=OverPartQOS GrpTRES=node=50 GrpJobs=60 \
  MaxTRES=cpu=48 MaxWall=8:00:00 MaxTRESPU=cpu=10,mem=5 \
  MaxTRESPA=cpu=15,mem=10 MaxJobsPU=10 MaxSubmitJobsPU=20 MaxSubmitJobsPA=30 \
  Priority=100
$ scontrol create reservation Reservation=training \
  StartTime=2024-03-20T10:00:00 \
  EndTime=2024-03-22T17:00:00 \
  Users=jwalls,nlee Accounts=biology Partition=normal \
  Flags=ANY_NODES,FLEX,IGNORE_JOBS
```

Node states can also be changed:

```console
$ scontrol update nodename=cn051 state=drain reason="ECC memory error"
$ scontrol update nodename=cn084 state=down reason="CPU dead"
```

## Documentation screenshots

Raw screenshots in `assets/screenshots/raw/` are generated by
`dev/docs-screenshots`. It drives the frontend served by Vite in a headless
Chromium with [Playwright](https://playwright.dev/python/). Each screenshot is a
_scene_, a Python function in `dev/screenshots/scenes/`.

The tool has two main commands, with distinct roles:

- `record` captures data: it runs the scenes against the development
  environment and saves the backend responses in a dataset committed in
  `dev/screenshots/dataset/`. It does not produce screenshots.
- `render` produces screenshots: it runs the scenes with backend responses
  served from the dataset, without gateway, agents or clusters.

The frontend is always served live by Vite, so UI changes and scenes tweaks
(crops, patches…) only require rendering again. Recording again is only
required when a scene requests new data (new scene, other page or filters), when
the API changes, or to refresh data.

### Requirements

Install Playwright (in `dev` extras) and its Chromium browser:

```console
$ pip install -e .[dev]
$ playwright install chromium
```

Screenshots use the Cantarell font (GNOME default) for consistent rendering,
whatever the host default font. Install it (`fonts-cantarell` on Debian and
Ubuntu) if `fc-list | grep Cantarell` returns nothing. Mouse cursors drawn in
screenshots are read from GNOME Adwaita cursors theme installed on host
(`/usr/share/icons/Adwaita/cursors`, `adwaita-icon-theme` package).

### Record

Recording requires the development environment (`dev/setup-dev-environment`)
and the Vite dev server running.

Screenshots show the current state of clusters (allocated nodes and cores, jobs
in all states): start loading the clusters with jobs about 30 minutes before
recording, so they have running and pending jobs as well as terminated jobs:

```console
$ firehpc load titan nova zenith --time-off-factor 1
```

The `--time-off-factor 1` option keeps the load of business hours at any time
of the day.

Jobs of this load just sleep a few minutes. Some data is then synthetic, with
patches: the history of dashboard charts (`fake_history()`), except the recent
actual load of the clusters, and the values of jobs metrics
(`fake_job_metrics()`).

Screenshots are nicer with a representative load, neither empty nor saturated
clusters:

- On titan, racks diagrams look best with 250 to 420 of the 512 nodes of
  _batch_ partition allocated, with free and partially allocated nodes. The
  CPUs per user limit of _standby_ QOS in FireHPC configuration keeps big jobs
  from filling the cluster.
- Jobs lists should mix running, pending and terminated jobs in various states,
  with few jobs blocked by limits (`QOSMax*` or `Assoc*` reasons): fix the
  limits blocking most jobs.
- Check that `firehpc load` is still running before recording: it stops on
  network failures.

The `prepare` command checks the load and warns when it is not representative.

The emulated titan cluster does not keep nodes states set by administrators
(drain, down): nodes with issues are set with patches.

Then prepare the clusters state and record all scenes:

```console
$ dev/docs-screenshots prepare
$ dev/docs-screenshots record
```

The `prepare` command is idempotent and requires the development environment
running. It creates a QOS with many limits and sets limits on an account on
nova, creates a reservation starting the next day on zenith (so it does not
block jobs of the load), and submits a job running on two nodes for an hour on
nova, as jobs of the load only run on their first node. It then checks the
clusters load through slurmrestd: running and pending jobs, pending jobs
blocked by limits, running GPU jobs on nova and allocated nodes on titan.

Recording logs in on the gateway with the identities used by the scenes:
`admin` (first member of FireHPC admin group) and `restricted` (user with
limited permissions on nova and zenith, denied on other clusters). Passwords are
read in `SLURMWEB_DEV_ADMIN_PASSWORD` and `SLURMWEB_DEV_RESTRICTED_PASSWORD`
environment variables or prompted. Sessions are cached in
`~/.cache/slurm-web-docs-screenshots/sessions.json` (readable by owner only) and
reused while the gateway accepts their tokens, so passwords are only asked
again when tokens expire. Tokens are never saved in the dataset. After a restart
of `dev/setup-dev-environment` (ex: to fix broken SSH tunnels after a network
failure), cached tokens are rejected and passwords are asked again.

Recording all scenes replaces the whole dataset, so all screenshots show
consistent data. Scenes can also be recorded individually
(`dev/docs-screenshots record nodes_hovering`), the other scenes keep their
data. Prefer recording all scenes when the load changed significantly: scenes
share requests (clusters, jobs lists…) and screenshots of a partial recording may
show data from different times. Then render the recorded scenes to update their
screenshots.

The dataset is reduced when responses are saved (`trim()` in scenes modules, ex:
latest points of metrics histories, selection of terminated jobs), to limit its
size in the repository.

### Render

Render all screenshots, or some scenes, with only Vite dev server running:

```console
$ dev/docs-screenshots render
$ dev/docs-screenshots render dashboard_light dashboard_dark
```

Add `--build` to generate shadowed screenshots and assemblies with
`assets/update-assets`. Then compare changed screenshots with the last commit
in `dev/screenshots/review.html`:

```console
$ dev/docs-screenshots review
```

Rendering is deterministic: rendering twice gives identical images. Check it
with `compare -metric AE` (ImageMagick) after writing a scene, a difference
usually reveals a request depending on the current time or an animation.

List scenes and their recording time with `dev/docs-screenshots list`. When a
scene fails, the page is saved in `dev/screenshots/failed/<scene>.png`. Requests
missing in the dataset are reported: record the scene again.

### Write scenes

A scene receives a `Shot` and returns the PNG image:

```python
@scene(
    "nodes_hovering",
    patches=[node_state("titan", "cn060", ["IDLE", "DRAIN"], "ECC memory error")],
)
def nodes_hovering(shot: Shot) -> bytes:
    shot.goto("/titan/resources")
    canvas = shot.page.locator("canvas").first
    shot.hover(canvas, at=(0.3, 0.55), cursor=True)
    return shot.clip(canvas, size=(733, 384), offset=(0, 13))
```

`render` writes the image in `assets/screenshots/raw/screenshot_<name>.png`. Options
of `@scene`: `identity` (`admin`, `restricted` or `LOGGED_OUT`), `viewport`,
`scale` (device scale factor, 2 for HiDPI), `mobile`, `dark`, `patches`,
`storage` (entries set in frontend local storage, ex: user settings such as
`{"showNodeNames": False}`), `sequences` and `params` to declare variants (ex: `params={"scheme": ["light", "dark"]}` with
name `dashboard_{scheme}`).

Main `Shot` methods:

- `goto(path)`: open a page and wait for backend requests, fonts and loading
  placeholders. Once the application is loaded, pages are opened with its
  router, like a user navigating in the application.
- `hover()`, `click()`: with `cursor=True`, a mouse cursor is drawn at the
  pointer position. It is the Adwaita cursor matching the CSS cursor of the
  hovered element (arrow, hand, text, not-allowed…), or the given cursor name.
- `hide(*selectors)`: hide elements, keeping the layout.
- `scroll_to(target)`: scroll the page so the target is at the top, below the
  sticky header.
- `wait(delay)`: wait for timers of the application to fire, ex: polling of
  data. When rendering, the clock of the page is advanced.
- `clip(target, size, anchor, offset, padding)`: capture a region around
  elements, `viewport()`: capture the whole viewport, `full_page()`: capture
  the whole page height.
- `stack(images)`: stack images vertically (ex: rows from multiple pages).
- `page`: Playwright page for anything else.

Patches (`dev/lib/shots/patches.py`) modify backend responses served to the
page, without changing the dataset: `node_state()` (also releases the CPUs of
nodes set neither allocated nor mixed), `config()`,
`branding(theme)`, `login_message(markdown)`, `no_login_message()`,
`fake_history(cluster, metric, period, keep)`, `fake_job_metrics(cluster)`,
`fake_job_metrics_summary(cluster)` and `json_patch()` for other cases. The
summary of jobs metrics is computed from the synthetic jobs metrics, it is not
recorded. The version in `/config.json` is always set to
the current project version, or to the version given to `render` with
`--app-version` (ex: before the version is bumped for a release).

Data that change between successive polls (ex: scheduling statistics trends)
require the `sequences` option of `@scene`, with regular expressions of the
polled paths: their successive distinct responses are recorded and replayed in
order.

Identifiers of jobs change with each recording: scenes of job pages open the
job by clicking the first row of a filtered jobs list (see
`dev/screenshots/scenes/job.py`).

## OIDC with Keycloak

To test SSO authentication, install [Podman](https://podman.io/) and start the
development environment with Keycloak. The realm is federated to the first
cluster’s FireHPC LDAP tunnel and the gateway is preconfigured for OIDC:

```console
$ dev/setup-dev-environment --with-keycloak
```

Keycloak uses the first selected cluster’s LDAP port and DN (for example `nova`
on port **3390** when all clusters are enabled). The gateway is generated with
`authentication.method=oidc` and issuer `http://localhost:8080/realms/slurm`.

Sign in with a FireHPC user password (same accounts as LDAP login).

In the Keycloak Admin Console (**realm `slurm`**, not `master`):

- **Users** does not list everyone by default: use the search box (for example
  `*` or a username) to see the 10 federated users after sync.
- **Groups** are imported automatically at startup (`sync_ldap_groups`); they
  come from `ou=groups,dc=cluster,dc=<first-cluster>`.

## Build Packages

Build development packages with Fatbuildr:

For example, Debian _trixie_ packages:

```console
$ fatbuildrctl --uri https://build.rackslab.io/devs build -a slurm-web -d trixie --sources 8.0.0~dev1@.
```

Or RPM _el8_ packages:

```console
$ fatbuildrctl --uri https://build.rackslab.io/devs build -a slurm-web -d el8 --sources 8.0.0~dev1@.
```
