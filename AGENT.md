# Working in this repository

Instructions for anyone — human or agent — making changes here.
`CLAUDE.md` points at this file; keep the guidance in one place.

## This repository is public and must stay generic

No personal names, no household details, no real entity ids from a live
system, no photographs or screenshots that carry either. Room keys are
descriptive (`office`, `livingroom`, `bedroom`, `bedroom_2`), owners in
examples are placeholders (`Alex`, `Sam`, `Jo`, `Kim`).

`questionnaire.yaml`, `multisplit.yaml` and `dashboard.yaml` in this repository
are **worked examples**, not anyone's deployment. A real deployment's answers
belong in a separate private repository, never here. Before committing, check
that a diff adds no name, address or identifying id.

Screenshots in `docs/images/` are published. Check them for names before
adding one — the text in a card is as public as the README.

## The architecture, in one rule

**The planner decides and writes nothing. The reconciler writes and decides
nothing.**

- `custom_components/multisplit/core/` is pure Python: the standard library
  only, no Home Assistant imports, no I/O, no clock, no state. `now` and the
  previous state are inputs. CI asserts this; it is what makes the behaviour
  testable in milliseconds.
- `reconciler.py` is the **only** thing that writes to hardware. It is
  idempotent and re-asserts the desired state every cycle, because several
  real devices quietly revert.
- Everything between them is an adapter and should be thin.

Almost every defect this project has had lived in the seam between our code
and Home Assistant's, not in the planner. Be most careful there.

## Configuration is generated, never hand-written

`questionnaire.yaml` is the authored source. It holds each question in the
words it was asked, the answer from a reference installation, and `why` —
what the number actually does.

```bash
python tools/build_config.py          # regenerate multisplit.yaml, spec.yaml, strings.json, en.json
python tools/build_config.py --ask    # walk through whatever is unanswered
python tools/build_config.py --check  # fail if the generated files have drifted (CI runs this)
```

Edit `questionnaire.yaml`, then regenerate. Never edit `multisplit.yaml`,
`spec.yaml`, `strings.json` or `translations/en.json` by hand — CI will
catch it.

**At runtime the config entry owns the configuration, not a file.**
`spec.yaml` ships the questions with the answers folded into defaults; the
entry stores only the answers that differ. The integration reads
`multisplit.yaml` once to seed a new entry and **never writes to the
configuration directory** — that rejected the HACS submission once, and it
destroys work it cannot see. See [DESIGN-configuration.md](DESIGN-configuration.md).

Labels and help text are generated into `strings.json` at build time and
shipped. Never regenerate them at runtime: an update overwrites the file and
the installed files stop matching the release.

**Nothing in the Python holds a threshold, a curve, an entity id or a room
name.** A missing key is an error, not a silent default: a hidden default is
indistinguishable from a hard-coded value. Where an answer is genuinely
unknown, the questionnaire states an `assume` and the generated line is marked
UNMEASURED, so the assumption is visible.

## Before you commit

```bash
python -m pytest -q
python tools/build_config.py --check
```

The suite runs in two halves, and CI runs them as two jobs. The pure core
tests need nothing but `pytest` and `pyyaml` — that is the point of them, and
the `core` job installs nothing else. `tests/test_config_flow.py` drives the
real thing through `pytest-homeassistant-custom-component` and skips itself
when that is absent. Anything touching the Home Assistant seam belongs in the
second half, because that seam is where every defect in this project has
been.

- **Bump `manifest.json` whenever you add a CHANGELOG entry.** Custom
  integrations need a version, and Home Assistant caches by it, so a fix
  shipped without a bump does not reach anyone. `tests/test_version.py` ties
  the two together.
- **A release is a tag *and* a GitHub Release.** A tag alone is invisible to
  the Marketplace, so users will not see the version.
- **The tag must match `manifest.json`.** The Marketplace takes the newest
  release's tag as the version available and the manifest as the version
  installed, so a disagreement gives every user an update that reinstalls and
  never clears. `.github/workflows/release.yml` fails a tag push that does not
  match -- but it runs after the tag exists, so it detects rather than
  prevents. Check the bump before tagging.
- **The release body is user-facing.** The Marketplace shows it under
  Settings -> Updates before Install, so it is read by someone deciding
  whether to restart the controller on their heating. Write it for them, not
  for the archive.
- Reference commits by the hash you actually read, not the one you expect.

## Traps that have already cost a day

- **Reserved platform names.** A module named for a Home Assistant platform is
  scanned by that platform. `intent.py` is why `comfort.py` has its current
  name; `tests/test_module_names.py` guards it.
- **Volatile attributes must be in `_unrecorded_attributes`,** or every tick
  is written to the recorder database.
- **Never await anything slow inside the control loop.** Telemetry buffers and
  flushes in the background for this reason.
- **Entity checks must wait for startup.** For the first seconds after a
  restart every climate entity reads as missing. Defer past
  `EVENT_HOMEASSISTANT_STARTED` plus a grace period.
- **Do not register an `async_listen_once` unsubscribe with
  `async_on_unload`** — it logs an unknown-listener error on every reload.
- **Stamping a timestamp on a no-data cycle fakes a state change.** It once
  forced a full rest period after every restart.
- **HACS installs `custom_components/` only.** Nothing else in this repository
  reaches a user's instance, and one repository is one HACS category.

## Git

**Check you are up to date before writing documentation.** `git fetch` and
compare against `origin/main` first. A stale clone once produced a complete
rewrite of a `ROADMAP.md` that already existed and was better; only the
rejected push caught it.

Never force-push `main`. If a push is rejected, read what is actually on the
remote and reconcile — the rejection is information, not an obstacle.
