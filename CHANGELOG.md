# Changelog

## 0.8.10 — 2026-12-04

**Fixed**

- **"Past target" was always zero.** It counted heating time with the room
  above the *top* of its comfort band — where cooling would start — which a
  room being heated all but never reaches. It now counts heating time with
  the room already above the temperature it was being heated to, which is
  what it was meant to say. Affects the card, the `multisplit.room_report`
  service and `tools/room_report.py`. Expect it to be above zero now: a unit
  is run a little past its target by design, so compare rooms rather than
  expecting none.

**Changed**

- Each figure in a room's detail on the feedback card says what it means
  when hovered over, and the README explains past target, unserved and on
  record.

## 0.8.9 — 2026-12-04

**Fixed**

- **"The name multisplit-schedule-card has already been used" in the log
  after an upgrade.** A browser tab left open across an upgrade is handed
  the new version of each card while the old one is still loaded, and
  defining a card twice is an error. It did no harm — the page kept the
  card it had — but it was logged every time such a page loaded a
  dashboard. Both cards now check before defining themselves. A refresh
  of the page still picks up the new card, as before.

## 0.8.8 — 2026-12-03

**Added**

- **A room feedback card**, `custom:multisplit-room-feedback-card`, in the
  card picker as *Multi-split room feedback*. Rooms are ranked by how long
  each holds its heat, with a line under each comparing it with the best —
  "loses heat 2× as fast as Office". Tap a room for the rest: time in its
  comfort band, share of the time heating, warm-up and cool-down rates,
  heating past target, time unserved and time with a window open, along
  with how much resting time the figure stands on and anything that makes
  it less trustworthy.
  - A room without enough resting time yet shows how far along it is rather
    than a number.
  - 7 days, 30 days or everything on file; it asks for the report when it
    opens and on refresh, not continuously.
  - It is served by the integration like the schedule card, so there is
    nothing to install. It reads `multisplit.room_report` and changes
    nothing.
  - It has no access check of its own. Who sees it is whoever Home
    Assistant shows the dashboard or view to.
- `multisplit.room_report` now gives each room's display name, and
  `resting_hours_needed`: how much resting time a cool-down figure waits
  for.

## 0.8.7 — 2026-12-03

**Added**

- **`multisplit.room_report`**, the room report as a service. It returns,
  for each room over a range, the share of time inside its comfort band,
  the share of time heating, warm-up and cool-down rates, heating past
  target, and time unserved or with a window open — the same figures as
  `tools/room_report.py`, from the same code, without needing a copy of the
  repository or a terminal. `days`, or `since` and `until`, pick the range;
  `room` picks one room.
  - It reads the telemetry file in the background a line at a time, the
    rotated file first, so a season of records is not held in memory.
  - A room counts as inside its band when it is within the controller's own
    deadband of it; a cool-down figure is withheld until the room has the
    resting hours set under Configure → Advanced → Feedback. `notes` in the
    response says what was left out and why.
- The README shows how to keep the report in a template sensor and lay it
  out on a dashboard.

**Internal**

- The report's arithmetic moved from `tools/room_report.py` into
  `core/report.py`, so the integration ships it. The tool is now only the
  reading, the table and the arguments.

## 0.8.6 — 2026-12-03

Feedback about each room, for whoever runs the system. Nothing about what
the controller decides or commands changes.

**Added**

- **A cool-down rate sensor per room**, `sensor.<room>_cool_down_rate`: how
  fast the room loses heat while its unit is off, in °C per hour. It is a
  property of the room rather than of the heat pump, needs no power meter,
  and is the simplest way to see which room costs the most to keep warm.
  - The state is the rate as observed. The `per_degree_above_outdoor`
    attribute divides out the weather, and is the figure to compare rooms
    with; `time_constant_hours` is the same thing as a duration.
  - It learns whenever the unit is *seen* off with the window shut and a
    temperature that can be trusted — so it works in shadow mode, where
    something else is driving the units.
  - It reads unknown until the room has rested for six hours in total, and
    older observations fade with a half-life of a week. Both are new
    questions under Configure → Advanced → Feedback; an installation that
    predates them gets those defaults.
  - What it has learned is kept across restarts.
- **`tools/room_report.py`**: one line per room from the telemetry file —
  time in its comfort band, share of time heating, warm-up rate, cool-down
  rate, heating past target, time unserved and time with the window open.
- Each telemetry record now carries `unit` for each room: what its unit was
  observed doing, as opposed to what the plan wanted. A unit switching on
  or off is recorded when it happens.

**Not included**

- Energy. Nothing here measures what a degree of heating cost; that needs a
  power or energy sensor per unit, which the integration does not read yet.

## 0.8.5 — 2026-12-03

Wider hardware support. No change on an installation that already works.

**Added**

- **Support for units that are not like the reference ones.** Nothing in
  the integration was ever specific to a make of heat pump, but two
  assumptions about the climate entity were, and both ended in the same
  command being written every interval for ever:
  - *The setpoint is fitted to the unit.* It is rounded to the step the
    entity reports and held inside its minimum and maximum before being
    compared or sent. A unit that takes whole degrees, asked for 20.5, used
    to read back 21 and be "corrected" indefinitely; a unit whose range
    stops at 18 refused every request for 16.
  - *A unit that ignores the mode is sent it separately.* Mode and setpoint
    still go in one call. If the setpoint arrives and the mode does not,
    that is noticed once — after the write interval, so a slow unit is not
    misjudged — and from then on the mode follows in a call of its own.

  On the reference Mitsubishi units nothing changes: they report a half
  degree step, take the mode in one call, and are sent exactly what they
  were sent before.
- The README says which heat pumps this works with, what a unit's climate
  entity has to offer, and what has only ever been tried on Mitsubishi.

**Changed**

- The repository description no longer names Mitsubishi. The integration
  was built on Mitsubishi units and is not specific to them.

## 0.8.4 — 2026-12-03

Brings the integration up to the **Bronze** tier of Home Assistant's
[Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/).
The tier is self-assessed — Home Assistant does not review custom
integrations — and `custom_components/multisplit/quality_scale.yaml` records
each rule, and the reason for each exemption.

**Fixed**

- **"Remove this one" now removes the room or outdoor unit.** Under
  Configure → Rooms (or Outdoor units) → Change, ticking it saved the record
  back unchanged. For the same reason, changing a record's key left the old
  record in place beside the new one; it now replaces it.
- **An outdoor unit can be added after setup.** Configure → Outdoor units →
  Add was always refused: a unit with no rooms is not a valid configuration,
  and every save is validated. It now goes straight on to the room form with
  the new unit chosen, and saves the unit and its first room together.
- **A room's temperature sensors can be left empty**, as the field's help
  has always said. The form dropped the empty list and the loader then
  reported the key as missing; it is now stored as an explicit empty list,
  during setup as well as under Configure.
- The README and `dashboard.yaml` named the away switch
  `switch.multisplit_away`. A new installation gets
  `switch.multi_split_away`; an existing one keeps whatever it has.

**Changed**

- **The services are registered when Home Assistant starts, and stay.**
  They used to appear when the integration finished setting up and vanish
  when it was unloaded, so an automation that ran during a reload, or after a
  failed start, was told the service did not exist. Now it is told that
  Multi-split climate control is not running. Nothing changes while it is
  running.
- The setup form that offers an existing `multisplit.yaml` explains what its
  one switch does.
- The README documents how to remove the integration and what it leaves
  behind, lists all nine services — `resume_schedule`, `export_config`
  and `import_config` were missing from the table — and describes Configure
  as it actually is: the menu is Sensors, Rooms, Outdoor units and Advanced.

**Internal**

- The coordinator is kept on the config entry (`entry.runtime_data`) rather
  than in `hass.data`, and the away switch declares `has_entity_name`. It is
  on no device, so neither its name nor its entity id changes.
- The setup and options flows are now fully covered by tests, and setting an
  entry up, the services and unloading are tested against a real Home
  Assistant for the first time.
- **CI's integration job was running against Home Assistant 2026.2, not
  2026.10.** It asked for Python 3.13, which Home Assistant dropped in
  2026.3, so pip resolved to the newest release that would still install.
  Nothing failed because nothing in the suite set an entry up; the first
  test that did hit `via_device_id`, which 2026.2 does not have. The job now
  uses Python 3.14 and fails if the Home Assistant it installed is older
  than the minimum `hacs.json` declares.

## 0.8.3 — 2026-11-30

**Changed**

- **The declared minimum Home Assistant version is 2026.10.0**, down from the
  2026.11.0 that 0.8.2 set an hour earlier. CI runs the full suite against
  2026.10.4, so the floor now names the minor line that is actually tested
  rather than one a minor above it.

  Declared at `.0` rather than at the tested patch deliberately: Home
  Assistant puts API changes in minors and fixes in patches, and the pinned
  patch moves whenever the fixture package is updated, so a patch-exact floor
  would be stale within weeks and would want a release every time to restore
  it.

  0.8.2 raised the floor to 2026.11.0 on the strength of a by-hand check,
  having moved off 2024.7.0 — which was the oldest version whose APIs the code
  uses and had never been run at all. Both of those were claims no build could
  support. This one can.

  The reason 2026.11 cannot be the tested floor is upstream and not going to
  be worked around: `pytest-homeassistant-custom-component` is how the Home
  Assistant test fixtures are obtained, its newest release pins 2026.10.4, and
  forcing Home Assistant to 2026.11 breaks it twice over — first on the
  `httpx2` aliasing that 2026.11 introduced, then on
  `homeassistant.components.logger._clear_logger_overwrites`, a private symbol
  the fixtures import and 2026.11 removed. When that package ships a 2026.11
  build, the pin moves and this floor moves with it.

  2026.11 and newer are still checked by hand every release, and 2026.11.3 was
  re-verified for this one: every module imports, and the climate members are
  the ones that version reads.

- Consequently the installation section documents HACS again, since
  2026.10 predates the Marketplace, and the climate compatibility swap is
  back to being *required* by the floor rather than kept for manual installs.

## 0.8.2 — 2026-11-30

The first release since the repository was accepted into the Marketplace
catalog, which makes the version numbers and the README load-bearing in a way
they were not when every user had typed the URL.

**Changed**

- **The declared minimum Home Assistant version is 2026.11.0**, up from
  2024.7.0. The old figure was the oldest version whose APIs the code uses,
  which made it a statement about what the integration was written for rather
  than what anyone had run it on — nothing below 2026.10 has ever been
  tested. The Marketplace enforces the new figure before it will install or
  update, so an installation on anything older stops being offered updates.

  It does not gate a manual copy into `custom_components`, and 2026.10 is
  known to work, so that path still loads. Unsupported rather than blocked —
  which is also why the climate compatibility swap added in 0.8.1 stays until
  2027.11 ([#18](https://github.com/paganl/ha-multisplit/issues/18)).

  One gap is worth knowing about: CI runs against the Home Assistant pinned
  by `pytest-homeassistant-custom-component`, currently 2026.10.4, because no
  release of that harness pins 2026.11 yet. The declared floor rests on a
  by-hand check against 2026.11.3 until it does.

**Documentation**

- **The documentation still described the 0.7 configuration model.** The
  README's Configuration and Upgrading sections, the `reload` service
  description and the header on exported YAML all said that Configure writes
  `questionnaire.yaml` and regenerates `multisplit.yaml`. Since 0.8 the
  answers live in the config entry and `reload` re-reads no file, so the
  advice to edit the configuration by hand and then reload did nothing
  whatsoever.

  The exported header matters most of the six places: `export_config` stamps
  it onto the YAML a user gets back, where it pointed at a
  `questionnaire.yaml` and a `tools/build_config.py` that exist only in this
  repository. `render_readme` makes the README the integration's
  documentation page inside Home Assistant, so it is what someone browsing
  the catalog reads before installing.

- The installation section no longer offers HACS before 2026.11, which the
  new floor rules out, and no longer says the repository is absent from the
  catalog.

**Release process**

- **A tag push whose `manifest.json` disagrees with the tag now fails CI.**
  The Marketplace reads the newest release's tag as the version available and
  the manifest as the version installed, so a mismatch gives every user an
  update that reinstalls and never clears. It runs after the tag exists, so
  it detects rather than prevents; `AGENT.md` says so.

**Internal**

- Removed `_config_path`, left behind when the configuration moved into the
  config entry.

## 0.8.1 — 2026-11-29

**Fixed**

- **The climate entity used the temperature members deprecated in Home
  Assistant 2026.11**, logging three warnings per room at startup and due to
  stop working in 2027.11. It now provides `native_current_temperature`,
  `native_target_temperature` and `_attr_native_temperature_unit`.

  The old names are still provided on Home Assistant before 2026.11, where
  core reads nothing else, but never alongside the new ones: *defining* a
  deprecated member is what logs the warning, whether or not anything reads
  it. So the two sets are swapped at import, not both written out.

  `min_temp`, `max_temp` and `target_temperature_step` were **not** renamed
  and are unchanged — they were always in the native unit.

  Verified against both 2026.10.4 and 2026.11.3: the right members on each,
  and no deprecation logged on 2026.11.

**Tests**

- `tests/test_climate.py` asserts the two forms are never both present, so
  the day CI moves to a newer core the wrong combination fails there rather
  than in somebody's log. The integration CI job now runs the whole suite
  rather than named files.

**Documentation**

- **A Requirements section in the README**, saying which Home Assistant
  versions are declared, which are actually tested, and that the two are not
  the same. The 2026.11 climate change and the 0.7.x upgrade path are
  written down there rather than only in a changelog nobody reads before
  installing.

## 0.8.0 — 2026-11-29

The configuration moves into Home Assistant. Setup is now a guided flow, and
nothing is written to the configuration directory. **Existing installations
upgrade without answering anything** — the entry imports the
`multisplit.yaml` it is already running on, once.

Both objections that held up the Marketplace submission
([hacs/default#14443](https://github.com/hacs/default/pull/14443)) were
symptoms of one thing: the file being the live source of truth. See
[DESIGN-configuration.md](DESIGN-configuration.md).

**Setup and reconfiguration**

- **Four questions, not thirty-eight.** Only the outdoor sensor, a solar
  export sensor, the outdoor units and the rooms have no sensible default.
  The other thirty-four ship with one — seventeen measured on a real
  installation, seventeen assumed — and live under **Advanced**, each
  carrying the reasoning for the number.
- **Rooms and outdoor units are added one at a time**, with an entity picker
  for the indoor unit and the sensors, and a dropdown for the outdoor unit.
  They used to be a YAML blob in a text box, which is where the reconfigure
  defects came from. Curves and pairs are still YAML, under Advanced only.
- **Clearing a field goes back to the shipped default** rather than storing
  the old value, so a later release that improves a default reaches
  installations that never overrode it.
- The whole configuration is validated through the real loader before any of
  it is kept, so a configuration that cannot start is never stored.

**Configuration**

- **The config entry owns the configuration.** Answers live in the entry's
  options. The options flow used to write `questionnaire.yaml` and
  `multisplit.yaml` into the configuration directory, which silently replaced
  whatever had been edited there, comments and all.
- **`multisplit.yaml` is read, never written.** A file already in the
  configuration directory is offered as a starting point at setup and
  imported once.
- **New service `multisplit.export_config`** renders the live configuration
  back out as commented YAML, so it can be kept in version control or used to
  set up another installation. Without it, a repository a configuration came
  from quietly becomes a document that still looks authoritative.
- **New service `multisplit.import_config`** re-seeds the entry from the
  configuration directory.
- **Translations ship static.** The integration used to rewrite its own
  `translations/en.json` at runtime, so every update overwrote it, the
  installed files stopped matching the release, and new labels only appeared
  after a restart.
- `spec.yaml` ships the questions with the reference installation's answers
  folded into defaults; `questionnaire.yaml` remains the authored source and
  generates it. `yaml_config.py` is gone.

**Fixed**

- **An optional question with no default was reported as missing**, so a
  fresh installation could not finish setup without a solar export sensor.
  Found by the new flow tests on their first run; it had never been reachable
  before, because the authored questionnaire always answered it.

**Tests**

- **`tests/test_config_flow.py` drives the flows against a real Home
  Assistant** through `pytest-homeassistant-custom-component`, as a second CI
  job. Every defect in this project has been in the seam with Home Assistant,
  and the suite could not reach that seam; this change is entirely in it. Two
  of the tests assert the review's objections directly: that a completed flow
  leaves the configuration directory byte-identical, and that the shipped
  translations are not rewritten.
- The pure core tests still need nothing but `pytest` and `pyyaml`, and the
  `core` job still installs nothing else.

## 0.7.2 — 2026-11-29

Documentation and examples only. No behaviour change, and no configuration
change is needed.

**Privacy**

- **The repository no longer carries anyone's household.** Real room names,
  owners and entity ids identified the people living in a house, in a public
  repository. The shipped examples are now generic — rooms are `office`,
  `livingroom`, `bedroom`, `bedroom_2` and `bedroom_3`, owners in examples are
  placeholders — and a real deployment's answers belong in a separate private
  repository. `questionnaire.yaml`, `multisplit.yaml` and `dashboard.yaml`
  here are worked examples, nothing more.
- The owner example in the integration's own strings changed with them, which
  is the only part of this that reaches an installed instance.
- A screenshot in `docs/images/` showed an owner's name; it does not now.
- Past commits still contain the old values. Git history was deliberately not
  rewritten: it would break every clone and the release tags, and GitHub can
  still serve old objects by hash regardless.

**Documentation**

- **`AGENT.md`**, the instructions for working in this repository — the
  architecture rule, the generated-configuration rule, the release checklist
  and the traps that have already cost a day. `CLAUDE.md` points at it so the
  guidance cannot drift between tools.
- The parked radiator-and-boiler plan in `ROADMAP.md` is written generically,
  about a kind of deployment rather than a particular building.

## 0.7.1 — 2026-11-04

Security fixes. The indoor units need a reinstall; the integration needs no
configuration change.

**Security**

- **OTA password on the indoor units.** `common/base.yaml` had no OTA
  password, so anything that could reach a unit on the network could flash
  it. The OTA component now has an id, `ota_esphome`, and every room file sets
  `password: !secret ota_password` on it (`!secret` is not allowed in a remote
  package). Add `ota_password` to ESPHome's `secrets.yaml`, copy the room files
  across, and install each unit; a unit without a password accepts the upload
  that sets it.
- **Room files pin the shared packages to a release tag** (`ref: v0.7.1`)
  instead of `main`, so a push to the repository cannot change the units'
  firmware. Move `ref` on when you upgrade.
- **`multisplit.reload` is admin-only.** It restarts the controller.
- **`serve.js`** (the local development server) listens on 127.0.0.1 only, and
  its path check uses `path.relative`: `startsWith` let
  `../ha-multisplit-other/...` read files in sibling folders.

## 0.7.0 — 2026-11-04

Changes made by hand now show up at once, the schedule card shows its
temperatures in a desktop browser, and the repository passes HACS's
validation: it has a license, a brand icon and a manifest category.

**Changed**

- **Changes made by hand apply at once.** Saving a schedule, turning a room's
  thermostat, away, **Follow schedule** and switching a room off or on now
  re-plan immediately, instead of through Home Assistant's debounced refresh,
  which held any second request within 10 seconds. A schedule saved from the
  card used to take 10–15 s to reach the room's thermostat with nothing to say
  it was pending; now the service call returns once the thermostat shows the
  new target, so the card's *Saving…* lasts until the change has applied.
  Sensor-driven re-planning is unchanged. Cycles are now serialised, so a
  cycle started by a person cannot interleave with the tick.

**Fixed**

- **Temperatures missing on the schedule card in a desktop browser.** The
  card switched to its phone layout — lines only, labels hidden — whenever it
  was narrower than 480 px, and a desktop dashboard column usually is. The
  overview layout now applies only on touch screens; with a mouse the labels
  stay at any width, and hovering a mark shows its day, time and temperature.

**Added**

- **MIT license** (`LICENSE`).
- **A brand icon** in `custom_components/multisplit/brand/`, which HACS
  requires.
- **Manifest category** `climate.heat_pumps_air_conditioning`.
- **README: room temperature sensors.** A room's sensor has to keep reporting
  while the temperature holds steady, or after 30 minutes the room falls back
  to the unit's return-air reading. A plain template sensor writes only on
  change. The new section explains this and the pitfalls, and
  `ha-package/multisplit_room_temps.yaml` is a trigger-based package for
  Evohome zones.

**Known issues**

- The indoor units' `remote_temperature_timeout: 30min` drops the room
  temperature when it holds steady for 30 minutes, because Home Assistant only
  sends ESPHome a changed value; the unit then runs on its own return-air
  sensor.
- A configured entity that does not exist is skipped silently, and a 0.0°
  reading is accepted (frost protection then heats).
- A restart forgets a heating run in progress, and a Home Assistant restart can
  briefly clear a unit's window lockout.

## 0.6.0 — 2026-10-31

The first full release since 0.4.0. Open windows now stand a room aside, the
schedule card gets **Follow schedule** and a window icon in place of the
house-wide Away button, and everything in 0.5.0 below — schedules, owners,
away and frost protection, shipped as betas 1–5 — is included.

**Added**

- **Open windows stand a room aside.** A room may name a `lockout_sensor`:
  while it is on, the room votes for nothing, is not counted as unserved, its
  unit is commanded off, and its status reads *window open*; it rejoins on the
  next cycle once the sensor clears. Before this the integration did not know:
  the cooling room kept voting for heat and its unit was re-commanded every
  write interval, only for the device's own lockout to refuse. Frost
  protection still wins over an open window, and a room switched off is
  still left alone.
- The indoor units publish their device-side lockout as a **Window Lockout**
  entity (`esphome/common/window_lockout.yaml`), on once the device's grace
  has passed. That is what `lockout_sensor` points at here, so the grace lives
  in one place; `lockout_grace` (minutes, default 0) is for a raw contact
  sensor instead.
- **Follow schedule** on the schedule card, and `multisplit.resume_schedule`:
  drops the room's thermostat override and takes it out of room away, so it
  is back on its schedule now. The house-wide away switch is left alone.
- Telemetry records each room's `window` (the sensor as read) and
  `window_open` (whether it stood the room aside); `tools/replay.py` feeds the
  former back in.
- **A window icon on the schedule card.** When a room is standing aside
  because a window or door is open, an open-window icon appears next to its
  name and on its tab, so a glance at the card shows which rooms have a
  window open without switching between them. Hover for what it means. The
  rooms' thermostats carry a `window_open` attribute for it.

**Changed**

- The schedule card no longer has an **Away** button. Every room has its own
  home/away presets, so a house-wide toggle on a per-room card was the wrong
  control; `switch.multisplit_away` is unchanged, and the card still shows a
  banner while it is on.
- The ESPHome room files fetch `esphome/common/` on every build
  (`refresh: always`). ESPHome caches remote packages where **Clean Build
  Files** does not reach, so with `refresh: 1d` a device kept building from
  an older copy. Copy the new room files into Home Assistant's ESPHome folder.

## 0.5.0 — 2026-10-29

Rooms now follow schedules set by the people whose rooms they are. Seen in
two days of shadow-mode telemetry: the household ran the bedrooms at 16–18°,
the office at 20° by day and 18° at night, and the living room at 22°, while
the planner gave every room the same 20°.

**Added**

- **Weekly schedules per room**, edited on a new dashboard card: one line per
  day, a mark wherever the temperature should change, holding until the next
  mark across midnight and round the week. Tap to drop a mark, drag to move
  it, copy a day to the weekdays, the weekend or every day. The integration
  serves the card itself — no separate install, no dashboard resource.
- **Owners.** A room may name its `owner`; they and administrators may edit
  its schedule, everyone else sees it read-only. No owner means admins only.
- **Guardrails**, enforced by the integration whatever the route: every mark
  inside the room's `min_target`/`max_target`, and no setting shorter than
  `min_block_minutes` (default 30), wrapping the week. The card shows a
  problem as it is made and will not save it. The configuration refuses a room
  range that would exclude the shared default or away target.
- **Away mode**: `switch.multisplit_away` sets every room to the away target,
  survives restarts, and clears manual overrides when switched either way. A
  room turned up by hand while away still heats.
- **One room away**: every room's thermostat has the presets *home* and
  *away*, so Home Assistant's own `climate.set_preset_mode` sends one room to
  the setback — from a presence automation, a voice assistant or any
  thermostat card. `multisplit.set_away` does it for several rooms, optionally
  `until` a time, or for the whole house with no room named. Like the house
  switch, it clears that room's override and survives restarts. The house
  switch wins: while it is on, a room cannot be set back to *home* alone.
- **Frost protection**, above everything else: a room below `frost_below`
  (7°) is heated until `frost_release` (10°) whatever its schedule, away
  state or override, and also when it has been switched off, its sensor has
  gone stale, heating is locked out by the weather or the season, or another
  room on the same outdoor unit wants cool. The unit is asked for its lowest
  setpoint and stopped at the release threshold; other rooms still honour
  their lockouts. A switched-off room is turned off again once released, and
  the off command repeats until the unit is seen off. Both
  thresholds are new questions in the questionnaire; a file without them
  loads with protection on and a notice saying so — the one default that is
  not "behave as before", because no floor is not a safe thing to have meant.
- `multisplit.set_schedule` service; `explain`, the room entities and
  telemetry now say where each target came from (`override`, `away`,
  `schedule`, `default`), and telemetry records `away`.

**Changed**

- **A thermostat turned by hand now holds until the room's schedule next
  changes**, not indefinitely. With no schedule it still holds until cleared.
  `multisplit.set_room_target` is unchanged.
- Requires Home Assistant 2024.7 or later, for serving the card.

**Fixed during the beta** (from an independent review, before any report from
a real install):

- **Away would have cooled an empty house.** The setback kept the normal 2°
  band, so every room above 18° wanted cooling while away — in field telemetry
  on 29 October, four of five rooms, held back only by the outdoor lockout.
  While away the band now reaches to the top of the setpoint range: away heats
  at the setback and never cools.

- An override with an `until` time from the UI's date picker (no time zone)
  made every cycle fail; it is now read as local time. This predates 0.5.0.
- The card redrew on every state change in the house, throwing away a time
  being typed and keyboard focus; it now redraws only when its room or the
  away switch changes, and never mid-edit.
- The away switch could show its old state for up to ten seconds after
  being flipped.
- A room's thermostat dial offered temperatures outside the room's range,
  which were then refused; it now stops at the range.
- A group with its own narrower setpoint range would have been rejected on
  upgrade; the shared targets are only checked against a range a room sets
  itself.
- `set_schedule` accepts unquoted times in automations (`at: 22:00`, which
  Home Assistant's YAML reads as minutes) and refuses a temperature that is
  not a real number. A schedule saved just before a reload is no longer lost.
- The room status sensor's `intent_source`, and `explain`, now report away.
- The card uses Home Assistant's time zone for "now" and "next change", not
  the browser's, and finds the away switch by a marker of its own.
- **A room steady below target was never heated when it relied on its unit's
  own sensor.** These units publish a reading only when it changes, so by age a
  steady room looked dead: in the first night of beta telemetry Bedroom sat at
  19° and Bedroom 3 at 18.5° for 4 and 5½ hours without being heated (in shadow
  mode, so only on paper). A unit's own reading is now trusted while the unit
  is reachable; one that drops off still goes unavailable and is refused.
  Replayed over that night, the time those rooms spent cold and unheated falls
  from 252 and 333 minutes to 28 and 22 (their normal rest periods).
  `stale_after_minutes` now applies only to separate room sensors.
- A stale room no longer carries a "banking solar" note it was not acting on.
- **The schedule card works on a phone.** Tapping a day opens it as a list
  — a time field, − and + for the temperature and × to remove each mark, *Add
  mark*, ‹ › through the week, and copy to other days — so nothing has to be
  dragged with a finger. A swipe over the card scrolls the page instead of
  dropping a mark: nothing happens until a press ends, and only a tap acts.
  Marks have a finger-wide touch area, and on a narrow card only the picked
  mark keeps its label so labels no longer collide. With a mouse, clicking a
  line still drops a mark and dragging still moves one; a day's name opens
  the list on any device.
- **A room may have several owners** (`owner: [Alex, Sam]`), so a shared
  bedroom can be edited by both people in it. A single name still works. The
  room entity's attribute is now `owners`, a list; the card reads either.

**Fixed**

- The shipped `multisplit.yaml` had Bedroom 2's entity as `…_bedroom_2_climat`; it is
  regenerated from the corrected questionnaire.

## 0.4.0 — 2026-10-29

**Added**

- **Banking solar surplus.** While the house is exporting, a room works
  `solar_boost` degrees into its comfort band — heating towards the top,
  cooling towards the bottom, never past the other end — so the building
  stores energy while it is the house's own rather than selling it back.
  Worth more from 1 January 2027, when net metering ends.

  It is offered only while one mode is permitted, because narrowing the band
  with both open would invite heat against cool; it does nothing with a band
  of zero. The sensor must hold a state for `settle_minutes` (default 10)
  before the plan follows it, in both directions: banking uses the surplus,
  so export can stop *because* banking started, and an unsettled latch would
  oscillate at the sensor's own pace. Unavailable counts as no surplus, and a
  restart never begins by banking.

  Configured in a new *Solar surplus* section of the questionnaire
  (`energy.surplus_sensor`, `energy.settle_minutes`) and per group
  (`policy.solar_boost`, default 1° in the shipped config). Files from before
  0.4.0 load with all three defaulted to never banking, with a notice each.
  Reasons, the group's `policy_reasons` and the `explain` service all say
  when it applies, and when it is on solar but declining to.

- **Telemetry for it.** Each record carries `surplus` (as the planner used
  it), `surplus_reading` (the sensor before settling) and each room's
  `intent` (its band before banking). A change in either surplus value is
  always written. `tools/replay.py --surplus on|off` replays with the signal
  forced, and banked cycles replay exactly.

**Changed**

- **The shipped comfort band is 2°** (was 0, a single setpoint): heat below
  20°, cool above 22°. It gives banking room to work — on surplus a room heats
  to 21°, on the grid it holds 20° as before — and it also stops cooling
  aiming at 20° once cooling is permitted.

## 0.3.1 — 2026-10-29

**Fixed**

- **Upgrading no longer breaks a configuration that loaded before.** A file
  written before 0.2.0 failed to load on 0.3.0 with `defaults.intent: missing
  required key 'band'`, though the behaviour it had always had is exactly a
  band of zero. Meanwhile `stale_grace_minutes`, added in 0.3.0, quietly fell
  back to a value in the code, so the two new keys disagreed about the rule.

  Both now follow one rule. A missing key is still an error, except a key
  added after a release, which takes the default it has had since: those are
  listed in one table (`ADDED_SINCE` in `core/config.py`), and each one filled
  in is logged as a warning naming the line to add, e.g.
  `defaults.intent.band is not set; using 0, the default since 0.2.0. Add
  'band: 0' to make it explicit.` No default is silent.

## 0.3.0 — 2026-10-29

Fixes found in the first shadow-mode telemetry (27–29 October 2026).

**Fixed**

- **Group mode is arbitrated on demand a room would act on.** A room 0.5°
  below target wanted heat (deadband 0.3) and chose its group's mode, then
  declined to run because it was inside its resume band (0.5). Group A
  switched to heat on Bedroom 2 alone 188 times without Bedroom 2 ever running, and
  once cooling is permitted the same vote would deny a room that *would* run
  in the other mode. A room not already running in a mode now votes for it
  only once it has cleared its resume band; it also stops accruing
  starvation while it waits inside it. Replaying the telemetry, Group A's
  mode changes fall from 116 to 4.
- **A sensor going quiet mid-cycle no longer abandons a running room.** A
  room that is idle still never starts on an untrustworthy reading. One
  already running now keeps its last decision for `stale_grace_minutes`
  (default 20) — still stopping at its cut-off on the last value seen — and
  then fails safe. Previously Bedroom 3 was dropped while heating at 18° against
  20°.
- **Freshness is time since the sensor last reported, not since its value
  changed.** Every stale flag in the telemetry came on exactly 30 minutes
  after the value last changed, with a reading present 88–100% of the time:
  a 0.5°-resolution return-air sensor in a steady room was stale for being
  steady (the office for 68% of the log). `last_reported` is now used where
  Home Assistant provides it.
- **An unknown outdoor temperature no longer lifts the cooling lockout.**
  The group chose cool at 13° outdoor on the two cycles the sensor dropped
  out. Unknown now keeps the previous cycle's lockouts; at start-up, with no
  previous answer, cooling is refused and heating permitted.

**Added**

- `tools/replay.py` replays telemetry through the planner, optionally with a
  forced outdoor temperature (`--outdoor`) or a different freshness rule
  (`--freshness availability`). It reproduces all 3,238 recorded decisions
  exactly, which is what makes it a fair way to test the heat-against-cool
  conflict before the weather allows it.

## 0.2.0 — 2026-10-28

**Added**

- **A comfort band.** A room can be given a range rather than a point: heat
  below 20, cool above 23, do not fuss in between. `defaults.intent.band` sets
  it, and a room may override it with its own `band`.

  This is the honest version of setting a unit to its own dual setpoint. A
  unit set to a band decides heat or cool for itself, from its own room, with
  no sight of the others sharing the compressor — a decision it has no
  business taking on a multi-split, where choosing costs every other room its
  mode. Expressed as intent, the same thing is arbitrated by the one component
  that can see the whole group, against the lockouts and the duty cycle, with
  a reason.

  Heating aims at the bottom of the band and cooling at the top, so neither
  drives the room further into it than asked. The cut-off is measured from the
  end being worked towards, so heating stops 1.5 °C above the *bottom*. Demand
  is the distance outside the band, so a room 1 °C short of a wide band is
  exactly as needy as one 1 °C short of a narrow one.

  The band also absorbs the overshoot tolerance rather than adding to it: a
  band wider than the tolerated overshoot already provides that separation,
  and stacking them would count it twice.

  **A band of zero is a single setpoint and behaves exactly as before**, which
  is the shipped default.

## 0.1.10 — 2026-10-27

**Added**

- `dashboard.yaml` is now a complete view rather than loose cards: a tile per
  room for control, a thermostat dial, the markdown card explaining every
  decision, and the outdoor units with their divergence counts.

  The tiles set `state_content: [hvac_action, current_temperature]`. A climate
  tile shows its hvac *mode* by default, which here is always `auto` — so the
  face of the card said nothing. `hvac_action` is what that room's unit is
  actually doing, and it can honestly be `idle` while its group heats.

## 0.1.9 — 2026-10-27

**Fixed**

- A room whose wanted mode is locked out was told "the group is heating".
  True, but not the binding constraint: it would be standing by whatever the
  group were doing. It now names the lockout, which is the difference between
  waiting for a turn and waiting for the weather.
- That room also accrued starvation for ever. Aging exists so a starved room
  eventually wins; a room whose mode is locked out cannot win at any weight,
  so the clock only produced an unbounded number that meant nothing. It now
  runs for genuine contention only.

**Added**

- `dashboard.yaml`: cards built from the integration's own entities, which
  show each group's mode with its reasoning and each room's status, target
  against measured, and why it is doing what it is doing.

  The old `multisplit-climate-card.js` predates this integration. Its mode
  request buttons call a script that no longer exists, so a request sits on
  "requested" for ever and cannot be cancelled or reversed — it is waiting
  for an answer from a system that has been deleted. There is nothing to
  request now: a room that wants the other mode accumulates weight until it
  wins. Remove that card rather than wiring it up.

## 0.1.8 — 2026-10-27

**Fixed**

- `Unable to remove unknown job listener` on every reload. The deferred
  startup check listened for `homeassistant_started` with a once-listener and
  registered its unsubscribe as an unload callback. A once-listener removes
  itself when it fires, so unloading afterwards asked Home Assistant to remove
  a listener it no longer had.
- The `via_device` deprecation introduced in 0.1.6. Linking a room's device to
  its outdoor unit from an entity's `DeviceInfo` goes through a path Home
  Assistant is removing in 2027.8. Both devices are now created during setup,
  where the parent's registry id exists, and linked with `via_device_id`;
  entities carry identifiers and nothing else.

## 0.1.7 — 2026-10-27

**Added**

- **A unit set to a temperature range is now detected and named**, at startup
  and in diagnostics, instead of failing silently. The reconciler reads and
  writes a single `temperature`; a dual-setpoint unit exposes
  `target_temp_low` and `target_temp_high` and no `temperature` at all, so
  the comparison reported a difference on every cycle and the write was
  refused on every attempt — for ever, quietly, with the divergence sensor
  permanently wrong.

  It is not worked around, because the clash is not really about service
  calls. Choosing between heating and cooling is the decision this system
  exists to take on behalf of every room sharing an outdoor unit, precisely
  because a room cannot see what the others need. A unit making that choice
  privately, from a band, is a second controller, and the two can only agree
  by accident. Writing a band would mean inventing how wide it should be —
  and a band wide enough to be accepted is wide enough for the unit to start
  deciding again.

## 0.1.6 — 2026-10-27

**Fixed**

- **A room that had never run was made to serve a rest period.** At startup
  the climate entities are not registered yet, so the first cycles see no
  temperature and every room stands by. The planner stamped the participation
  clock on those cycles, so when readings arrived each room looked as though
  it had just stopped and had to sit out a full rest — 25 minutes in mild
  weather — before it could heat. After every restart. `since` is now set
  only by a real transition, which is what `RoomRuntime.elapsed` already
  assumed.

**Changed**

- **Each room is its own device**, linked to its outdoor unit with
  `via_device`, instead of every room entity hanging off the compressor it
  shares. `climate.group_b_office` becomes `climate.office`, and
  `sensor.group_a_living_room_status` becomes `sensor.living_room_status`.
  Home Assistant still shows the rooms nested under the unit that constrains
  them, which is the relationship worth modelling — it just stops putting the
  unit's name in every room's id.

  Home Assistant keeps an entity id once assigned, so an existing install
  keeps its old ids. To pick up the new ones, delete the integration from
  Settings → Devices & services and add it again; nothing is lost, because
  all configuration lives in `multisplit.yaml`.

## 0.1.5 — 2026-10-27

**Fixed**

- The missing-entity check ran at setup and reported every room. Home
  Assistant does not order integration startup, so when this one came up the
  integration providing the climate entities had often registered none of
  them — and the check said all five were absent. Alarming, wrong, and worse
  than silence, because it teaches you to ignore the warning that will one
  day be right. It now waits for Home Assistant to finish starting and then
  for a grace period derived from the tick.

  The giveaway in the report was that not one of the five carried a "did you
  mean" suggestion: with an empty climate domain there was nothing to compare
  against.

  Nothing depended on the check. `measurement.collect` re-reads every entity
  every cycle, so a room whose entity appears late starts working on its own;
  the warning only ever explained one that never does.

## 0.1.4 — 2026-10-27

**Fixed**

- Reconfiguring the groups or rooms section corrupted its own answer.
  Validating a `records` answer returned the shape the *configuration* wants
  — entries keyed by id — and that was written back into
  `questionnaire.yaml` as the answer. It is not a valid answer, so the field
  showed the wrong thing and the next edit of that section failed with
  "expected a non-empty list of entries". Checking an answer and
  transforming it are now separate: `validate` keeps the authored list,
  `to_config` keys it for the generated file.
- A questionnaire already damaged by that bug repairs itself: a keyed mapping
  where a list belongs is accepted and normalised on read.
- Group and room fields in the reconfigure form were rendered as one long
  line of inline YAML. They are now block style, one entry per line group,
  while curve points stay inline as the `[outdoor, value]` pairs they are.

## 0.1.3 — 2026-10-27

**Fixed**

- The missing-entity warning said "1 configured entity do not exist". The
  noun was pluralised and the verb was not.

**Added**

- That warning now suggests the id the entity was probably meant to be. On
  the instance this came from, a room was configured as
  `…_bedroom_2_climat` where every other room ends in `climate`: one character,
  and that room silently never got a temperature. Matching is on absolute
  character difference rather than a similarity ratio, because these ids are
  long and almost entirely boilerplate — two completely different rooms score
  over 0.85 similar, so a ratio would confidently suggest the wrong room.

## 0.1.2 — 2026-10-27

Upgrading from 0.1.0 failed, because the configuration file is versioned
with the code and nothing said so.

**Fixed**

- A missing key was reported twice — once as missing, once as failing the
  range check that followed — so a file with three things wrong with it
  reported four problems that read as unrelated faults. Range checks are now
  part of reading the value.
- Configuration problems are logged one per line before the exception is
  raised. A multi-line exception message is the first thing a log viewer
  collapses, and the list is the only useful part: a count of four with the
  four lines missing tells nobody anything.
- `priority: 0` was silently becoming `1.0` instead of being rejected.

**Added**

- When required keys are absent rather than wrong, the error says that this
  usually means the file was generated by an earlier version, and gives the
  two ways to regenerate it.

## 0.1.1 — 2026-10-27

First version to have actually run inside Home Assistant. All three fixes
came from a live log rather than from testing.

**Fixed**

- `intent.py` renamed to `comfort.py`. `intent` is a reserved name: Home
  Assistant's voice-assistant component scans every integration for a module
  called `intent` and calls `async_setup_intents` on it, so the comfort-intent
  resolver was loaded as a voice platform and raised `AttributeError` on every
  start. A test now fails the build if any module takes a reserved name.
- Volatile attributes are no longer recorded. `reason` is prose and `measured`
  moves continuously, so recording them wrote a database row every tick on
  sensors that genuinely change a few times an hour. States, and the
  `overshoot` sensor built for history, are unaffected.
- Telemetry writes moved off the control loop. They went through Home
  Assistant's shared executor, which one badly behaved integration can occupy
  entirely for a minute at a time — making the thermostat's responsiveness
  depend on it. Records are now buffered, batched and flushed by a background
  task, bounded at 240 cycles, with queued and dropped counts in diagnostics.

**Changed**

- Cycles are recorded on change rather than on every tick. The old behaviour
  was 4.9 MB a day, so the file held five days while the participation curves
  need a season — it would have rotated away the data it was collecting. A
  line is written when a mode, target, want or divergence changes, or a room's
  temperature moves more than a threshold (which is what gives a room's coast
  after switch-off its resolution), plus a heartbeat. About 0.13 MB a day.
- The cooling lockout is 20 °C and the heating lockout 24 °C, from HARVEST §E.
  The setpoint range is 16–26: it was given as 18–26, which could not hold
  alongside a 16 °C away target, because the setback would have been clamped
  to 18 and silently never taken effect.
- Comfort targets are configurable: default 20 °C, away 16 °C.

**Added**

- Cross-field validation at load time: a comfort target outside the setpoint
  range, and lockouts that cross over to leave an outdoor band where neither
  mode is permitted, are both refused with the number to change.
- A startup warning naming every configured entity that does not exist.

## 0.1.0 — 2026-10-26

First installable release. Ships in shadow mode: the plan is computed and
published every tick and nothing is written to any unit.

- The decision layer: `core/model.py`, `core/planner.py`, `core/policy.py` —
  standard library only, no Home Assistant, so every scenario that is slow or
  seasonal in a building is a unit test that runs in microseconds.
- The integration: coordinator, reconciler as sole writer, climate, sensor and
  binary_sensor platforms, diagnostics, and services (`explain`,
  `set_room_target`, `clear_override`, `reload`).
- Configuration is `multisplit.yaml`, generated from `questionnaire.yaml`,
  editable from the command line or through the Configure form.
- Telemetry, and `tools/fit_curves.py` to read it back into a suggested curve.
