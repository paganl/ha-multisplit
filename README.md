# Multi-split climate control

**Room-by-room comfort for a multi-split heat pump in Home Assistant — one
outdoor unit, several rooms, and a controller that knows they have to share.**

[![Latest release](https://img.shields.io/github/v/release/paganl/ha-multisplit)](https://github.com/paganl/ha-multisplit/releases)
[![Tests](https://github.com/paganl/ha-multisplit/actions/workflows/tests.yml/badge.svg)](https://github.com/paganl/ha-multisplit/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/github/license/paganl/ha-multisplit)](LICENSE)

[![Open this repository in your Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=paganl&repository=ha-multisplit&category=integration)

A multi-split has several indoor units on one outdoor unit, and the outdoor
unit can heat or cool but not both at once. A thermostat per room pretends
each room can have what it asks for. On this hardware that is not true, and
the result is the familiar one: rooms that overshoot, rooms that sit at the
wrong temperature, and nothing that says why.

This integration makes the decision once, for the whole outdoor unit, and
tells every room what it got and the reason.

- **Local.** It talks only to Home Assistant's own climate entities. No
  cloud, no account, nothing to install beside it.
- **Safe to try.** It starts in *shadow mode*: it works out what it would do
  and shows you, and commands nothing until you say so.
- **Not tied to a make.** Built and measured on Mitsubishi units, the only
  make it has run on so far. See [Which heat pumps](#which-heat-pumps).

## What you get

### One decision per outdoor unit, and the reason for it

<img src="docs/images/room-thermostat.png" alt="A room's thermostat dial showing Heating, 21.5° target and 20° measured, with the home and away presets, and beneath it the decision in words: heating up, 20.0° now and aiming for 21.5°, running in home mode" width="420">

Every room's demand is weighed and the outdoor unit gets one mode. A room
that has waited gains a growing claim, so it wins eventually without anyone
intervening. Each indoor unit is rested before it overshoots, which is what a
multi-split does when one room is nearly satisfied and another is working
hard. And every room says, in words, what it is doing and why: *heating up,
20.0° now and aiming for 21.5°*, or *standing by — wants cool, the group is
heating*.

### A week each room's owner can set

<img src="docs/images/schedule-card.png" alt="The schedule card for the living room: a line per day, Monday to Sunday, with marks at 18°, 20°, 21.5° and 22°, coloured from slate for setbacks to amber for comfort" width="420">

A dashboard card with one line per day. Drop a mark where the temperature
should change; drag it to move it. It works on a phone. Each room can belong
to the person whose room it is, guardrails keep every setting inside what
the room and the compressor allow, and an away mode covers the house or a
single room. More in [Schedules and away](#schedules-and-away).

### Feedback on the rooms themselves

<img src="docs/images/room-feedback-card.png" alt="The room feedback card: three rooms ranked by how long each holds its heat, Office at 40 hours, Living room at 33 and Bedroom at 20, each with a bar and a line comparing it with the best. Bedroom is open, showing its figures. A fourth room is still learning." width="420">

Which rooms hold their heat and which do not. The integration measures how
fast each room cools while its unit is off, divides out the weather, and
ranks them: *loses heat 2× as fast as Office*. No power meter needed. Tap a
room for how comfortable it was kept and how hard its unit worked to do it.
It is the quickest way to find the draught, the window that is always open,
or the room that costs twice what its neighbour does. More in
[Room feedback](#room-feedback). *The rooms in the picture are invented.*

### And the rest

Frost protection that overrides everything, weather lockouts that say why,
a comfort band instead of a single setpoint, banking of solar surplus as
heat, and readings it will not trust when they go stale. The full list is
under [Everything it does](#everything-it-does).

## Is it for you?

It fits if you have a multi-split heat pump whose indoor units already
appear in Home Assistant as climate entities, and you want the rooms
coordinated instead of competing.

It is honest about where it stands:

- It has run one real home since 31 October 2026, and the shipped defaults
  are that home's measured numbers. They are a sound start elsewhere and
  will want tuning; the telemetry and a fitting tool exist for that.
- It has only been run on Mitsubishi units. Other makes should work and have
  not been tried. If you try one, [say how it went](https://github.com/paganl/ha-multisplit/issues/new?template=other-make.yml) —
  that is the most useful thing you can send.
- Cooling has been built and tested, and has not yet run a summer.
- It needs Home Assistant 2026.10 or later.

## Get started

1. **Install it.** Use the button at the top of this page, or search
   Settings → Marketplace for *Multi-split climate control*. Restart Home
   Assistant.
2. **Add it.** Settings → Devices & services → Add integration. It asks for
   an outdoor temperature sensor, your outdoor units and your rooms.
   Everything else has a default.
3. **Watch it in shadow mode.** It shows what it would do without touching
   a unit. When that matches what you want, switch it to live.

Then add the two cards to a dashboard:

```yaml
type: custom:multisplit-schedule-card
```

```yaml
type: custom:multisplit-room-feedback-card
```

Full steps, HACS and manual installation are under [Installation](#installation).

## Where it is going

**Towards 1.0.** 1.0 means the behaviour and the configuration are settled
and the integration copes with its own failure modes: a missing entity
raises a repair instead of being skipped, a nonsense reading is rejected, a
run in progress survives a restart, and two weeks of telemetry turn up
nothing new.

**Then, deeper feedback about the building.** The room feedback today is a
heating-season figure. Next:

- cooling as well as heating, so it works all year
- night and day apart, so the sun stops flattering a room
- which way a room faces, and whether it has blinds
- energy, where a unit reports it: what a degree actually cost
- a written review of the figures in plain language, from whichever AI
  model you have set up in Home Assistant, local or cloud

**And** translations, so it reads in your language.

The detail, with the reason for each item, is in [ROADMAP.md](ROADMAP.md).
What has changed is in [CHANGELOG.md](CHANGELOG.md).

## Contents

- [Everything it does](#everything-it-does)
- [Which heat pumps](#which-heat-pumps)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Schedules and away](#schedules-and-away)
- [Solar surplus](#solar-surplus)
- [Room feedback](#room-feedback)
- [Telemetry](#telemetry)
- [Entities](#entities) and [Services](#services)
- [How it is put together](#how-it-is-put-together)
- [Dashboard](#dashboard)

## Everything it does

- **Decides one mode per outdoor unit** by weighing every room's demand, with
  resistance to changing its mind and a growing claim for rooms that have gone
  unserved. No request-and-approve protocol: a genuinely starved room wins
  eventually, on its own.
- **Duty-cycles each indoor unit.** A unit on a multi-split cannot modulate
  below its minimum capacity, and compressor speed is set by whichever room is
  working hardest — so a nearly-satisfied room gets more output than it needs
  and overshoots. It is stopped past a measured threshold and rested for a
  period that depends on the outdoor temperature.
- **Refuses what the weather forbids**, with hysteresis so it cannot flap, and
  says so in words rather than just doing nothing. An outdoor sensor that
  drops out never lifts a lockout.
- **Follows each room's own week.** The room's owner sets a schedule on a
  dashboard card: one line per day, a mark wherever the temperature should
  change. Guardrails keep every mark inside the room's allowed range and
  every setting long enough not to short-cycle the compressor.
- **Has an away mode, for the house or one room.** One switch drops every
  room to its setback; a room's own *away* preset does it for that room
  alone. Away heats at the setback and never cools. A room someone turns up
  by hand still heats.
- **Will not let a room freeze.** Below 7° a room is heated until it reaches
  10°, whatever else is set — away, switched off, a stale sensor, a lockout
  or the season.
- **Works to a comfort band, not a point.** Heat below 20, cool above 22, do
  not fuss in between — arbitrated across the whole outdoor unit rather than
  left to each indoor unit's own dual setpoint.
- **Banks solar surplus.** While the house is exporting, rooms heat a little
  further into their band, so the building stores energy that would otherwise
  be sold back cheaply.
- **Fails safe on bad readings.** An idle room never starts on a stale or
  missing temperature; a running one keeps its last decision for a short grace
  and then stops.
- **Tells you which rooms leak.** Each room gets a cool-down rate — how fast
  it loses heat while its unit is off — and a report over the telemetry
  compares rooms on comfort, effort and heat loss. See
  [Room feedback](#room-feedback).
- **Explains itself.** Every decision carries the reason produced by the code
  that made it. `multisplit.explain` answers "why is this room standing by?".

## Which heat pumps

Any, in principle. The integration never talks to a heat pump: it reads and
commands the `climate` entity that some other integration provides for each
indoor unit, through Home Assistant's standard climate services. How that
entity reaches the hardware — ESPHome on the unit's service port, a
manufacturer's local API, a cloud account — is not its business.

**What each indoor unit's climate entity has to offer:**

| | |
| --- | --- |
| **`heat`, `cool` and `off`** | The three states it is ever put in. A unit that only offers `auto` or `heat_cool` cannot be driven: choosing the mode is the point. |
| **A single target temperature** | A unit set to a low/high range is detected, reported once in the log and left alone. Switch it to a single setpoint. |
| **A current temperature** | Or give the room a temperature sensor of its own, which is better anyway — see below. |

**What it adapts to by itself:**

- *The unit's step and range.* A setpoint is rounded to the step the entity
  reports and held inside its minimum and maximum before it is sent, so a
  unit that takes whole degrees is asked for 21 rather than 20.5, and one
  that stops at 18 is not sent 16.
- *How the unit takes a mode.* Mode and setpoint are sent in one call. If a
  unit takes the setpoint from that call and ignores the mode, that is
  noticed the first time and the mode is sent separately from then on. The
  log says so once.

**What has only been tried on Mitsubishi.** Everything. The reference
installation is five Mitsubishi indoor units on two outdoor units, driven
locally through ESPHome (the [`esphome/`](esphome/) directory holds that
configuration, and is the only Mitsubishi-specific thing in this
repository). On another make, expect to look at three things:

1. **The shipped defaults were measured on that installation** — the
   lockout temperatures, the cut-off offset, the rest periods. They will run
   anywhere and are a reasonable start, but they are one system's numbers.
   The telemetry file and `tools/fit_curves.py` exist to re-fit them from
   your own.
2. **A cloud-connected unit is slower and may be rate-limited.** The
   controller re-asserts the state it wants on every cycle, because local
   units quietly revert. If your integration polls a cloud API, raise the
   write interval under **Configure → Advanced** so a command has time to
   be reflected before it is compared.
3. **Temperatures are assumed to be in °C.** The defaults and the comfort
   band are Celsius figures.

Start in **shadow mode**, which is the default: the plan is published and
nothing is commanded, so `sensor.<group>_divergence` and `multisplit.explain`
show what it *would* do to your units before it does anything. If you run it
on another make — working or not —
[a report](https://github.com/paganl/ha-multisplit/issues/new?template=other-make.yml) saying which, and
through which integration, is the most useful thing you can send.

## Requirements

| | |
| --- | --- |
| **Home Assistant** | **2026.10.0** or newer. Enforced before install or update. |
| **Python** | Whatever Home Assistant runs on. The decision layer is tested on 3.12 and 3.13. |
| **Dependencies** | `frontend` and `http`, both built in. No external packages, no cloud account, nothing to log in to. |
| **Marketplace or HACS** | Only for installing. Once installed the integration does not use it. |

**Why that number.** CI runs the full suite against 2026.10.4, the version
pinned by `pytest-homeassistant-custom-component`, which is how the Home
Assistant test fixtures are obtained. The floor is declared at the start of
that minor line rather than at the exact patch, because Home Assistant lands
API changes in minors and fixes in patches, and because the pinned patch
version moves whenever that package is updated — a floor tied to it would go
stale every few weeks.

Releases up to 0.8.1 declared 2024.7.0, the oldest version whose APIs this
code uses: a statement about what the integration was *written* for, across a
two-year window none of it had ever been run on. 0.8.2 briefly declared
2026.11.0, which nothing automated could reach, so that floor rested on a
single by-hand check. This one sits on a green build of the minor it names.

**Newer versions are checked, not guessed at.** 2026.11.3 is verified by hand
each release: every module imports, and the climate members are the ones that
version reads. What is not automated is the full suite above 2026.10.4, and
that waits on the fixture package, which cannot run against 2026.11 yet —
it imports private Home Assistant internals that 2026.11 removed.

**A manual install is not gated at all.** `hacs.json` is read by the
Marketplace and by HACS, not by Home Assistant, so copying the integration
into `custom_components` by hand bypasses the check entirely.

**2026.11 changed the climate API.** Home Assistant renamed the climate
temperature properties with a `native_` prefix in 2026.11 and removes the old
names in 2027.11. From 0.8.1 the integration provides whichever set the
running version reads, so both sides of that change work and neither logs a
deprecation warning. On 0.8.0 and earlier, Home Assistant 2026.11 logs three
warnings per room at startup; they are harmless, and upgrading clears them.

The swap is required while the floor is below 2026.11, and stays until
2027.11 regardless. Tracked in
[#18](https://github.com/paganl/ha-multisplit/issues/18).

**Upgrading from 0.7.x** imports the `multisplit.yaml` the installation is
already running on, once, and asks nothing. Leave that file where it is until
the upgrade has run.

## Installation

### Marketplace

[![Open this repository in your Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=paganl&repository=ha-multisplit&category=integration)

The button opens this repository in your own Home Assistant. Install it, then
restart Home Assistant.

It was accepted into the Marketplace catalog on 29 November 2026, so once the
catalog refresh has picked it up you can also find it by searching
Settings → Marketplace for **Multi-split climate control**. Until then the
button is the quickest route, or Settings → Marketplace → **Add from link**
with `https://github.com/paganl/ha-multisplit`, which installs the same thing.

### HACS, before 2026.11

The Marketplace only exists from 2026.11; before that the same catalog is
reached through HACS. The button above works there too, or add this
repository under HACS → ⋮ → **Custom repositories** with category
**Integration**, then install and restart.

### Manually

Copy `custom_components/multisplit` into your Home Assistant `custom_components`
directory and restart. Nothing checks the minimum Home Assistant version on
this path — see Requirements.

### Then

1. Add the integration: Settings → Devices & services → Add integration →
   Multi-split climate control. It asks four things: the outdoor temperature
   sensor, a solar-export sensor if you have one, your outdoor units, and
   your rooms. Everything else ships with a default, and the defaults have
   run a real installation — change them later under **Advanced**, where
   each one carries the reasoning for the number.
2. To start from a configuration you already have, put `multisplit.yaml` or
   `questionnaire.yaml` in the configuration directory before step 1 and
   setup offers to use it. It is read once and **never written**. The
   `multisplit.export_config` service renders the live configuration back
   out as commented YAML — for version control, or to set up a second
   installation.
3. It starts in **shadow mode**: the plan is computed and published, but no
   unit is commanded. Leave it there until you have compared what it would
   have done against what your existing automations actually did.

### Removing it

1. Settings → Devices & services → Multi-split climate control → ⋮ →
   **Delete**. That stops the controller and removes its devices and
   entities. It commands nothing on the way out: every unit stays in
   whatever state it was last given, so set them how you want them left —
   or hand them back to your own automations — first.
2. Uninstall it under Settings → Marketplace (or HACS, before 2026.11), or
   delete the `custom_components/multisplit` directory if you copied it by
   hand. Then restart Home Assistant.
3. Take any `custom:multisplit-schedule-card` off your dashboards. The card
   is served by the integration, so there is no resource entry to delete.

Two things are deliberately left behind, because they are yours rather than
the integration's: the telemetry file in the configuration directory
(`multisplit-telemetry.jsonl` unless you renamed it, and its `.1` rotation),
and any `multisplit.yaml` or `questionnaire.yaml` you put there yourself.
Delete them if you do not want them. Schedules and overrides are kept in
`.storage/multisplit.state` in the configuration directory, and can be
deleted the same way.

## Configuration

The configuration lives in the config entry, where Home Assistant keeps it,
and not in a file. **Configure** — Settings → Devices & services →
Multi-split climate control — is how to change it: every question is a form
field carrying its default and the reasoning for the number, grouped as
Sensors, Rooms, Outdoor units and Advanced. Saving restarts the controller.
Nothing on disk is read or written.

- **Rooms** and **Outdoor units** each offer *Change* and *Add*. Changing one
  opens the same form with a **Remove this one** switch at the bottom.
- **Adding an outdoor unit asks for its first room straight away**, and saves
  the two together: a unit nobody is on is not a valid configuration. For the
  same reason a unit cannot be removed while rooms are still on it — move or
  remove the rooms first.
- A room's **Room temperature** list can be left empty; the room then falls
  back to the indoor unit's own sensor, which reads warm while heating.
- Every save validates the whole configuration first. If it would not
  start, the form says what is wrong and nothing is saved.
- Under **Advanced**, clearing a field puts it back to the shipped default.

No threshold, curve, entity id or room name appears in the Python. The
questions ship as `spec.yaml` inside the integration: each one in the words
it was asked, its default, and `why` — what the number does.

YAML is still how a configuration travels. `multisplit.export_config` renders
the live configuration as commented YAML, for version control or to seed
another installation, and `multisplit.import_config` reads such a file back.
Setup offers the same import when it finds `multisplit.yaml` or
`questionnaire.yaml` in the configuration directory. Both are read once;
nothing consults them afterwards, so editing one by hand has no effect.

This repository is the other end of that. `questionnaire.yaml` holds a worked
set of answers, and `tools/build_config.py` turns it into the shipped
`spec.yaml`, the example `multisplit.yaml` and the translations. The
generator is the integration's own code, so the form and the file cannot
disagree.

```bash
python3 tools/build_config.py --ask     # walk through what is unanswered
python3 tools/build_config.py           # regenerate spec, config, translations
python3 tools/build_config.py --check   # fail if anything has drifted
```

A missing key is an error rather than a silent default — a hidden default is
indistinguishable from a hard-coded value, since you cannot see it, cannot
change it from the config, and it surfaces later as mysterious behaviour.
The one exception is a key added after a release, so an upgrade does not break
a file that loaded before it: it takes the default it has had since, and Home
Assistant logs a warning naming the line to add.
Where an answer is genuinely unknown the spec states an assumption instead
of a default, and the generated line is marked `UNMEASURED`.

### The comfort band

`defaults.intent` sets the target and the band above it: with
`default_target: 20` and `band: 2`, a room heats below 20, cools above 22 and
is left alone in between. Heating aims at the bottom of the band and cooling
at the top. A room may set its own `band`. A band of zero is a single
setpoint.

### Upgrading

Install the new version and restart. There is no file to copy across and
nothing to regenerate, because the answers stay in the config entry; settings
added since take their defaults, chosen to behave as before. The same holds
for a `multisplit.yaml` from an earlier version when it is imported, and each
default it falls back on is logged, e.g.

```
multisplit: defaults.intent.band is not set; using 0, the default since 0.2.0. Add 'band: 0' to make it explicit.
```

### Going live

Set `apply_to_hardware` to true under **Configure → Advanced**. Until then
nothing is written to any unit.

### Room temperature sensors: use a trigger-based template

A room's `temperature_sensors` must keep reporting while the temperature
holds steady. A sensor that has not reported for `stale_after_minutes` (30)
is treated as stale, and the room falls back to the indoor unit's
return-air reading. That reading runs 3–5° warm while heating, so the room
stops early.

A plain template sensor that copies another entity's value, for example
`{{ state_attr('climate.sam_s_bedroom', 'current_temperature') }}` from
an Evohome zone, writes state **only when the value changes**. Its
`last_reported` stops moving whenever the room holds steady. Field telemetry
(1–3 Nov 2026): susan , sam and the office were on return air 34–57% of the
time, each fallback starting 30 min after the TRV value last changed. sam
stopped heating five times at 19.7–20.7° against a 21.5° cut-off. The source
`climate.*` entity itself is rewritten on every poll; only the template loses
that.

Fix: make the template trigger-based, so it rewrites every few minutes:
[`ha-package/multisplit_room_temps.yaml`](ha-package/multisplit_room_temps.yaml).
Notes from setting it up:

- **No `float(default=0)`.** A failed cloud poll then reads 0.0, which is
  accepted and triggers frost-protection heating (seven times in two days).
  Use an `availability` template instead, so the sensor goes unavailable and
  the integration moves on to the next source.
- **Check that the source is alive too.** A sensor that rewrites itself every
  5 min would otherwise hide a dead source behind a frozen value. The package
  marks the sensor unavailable once the zone's own `last_reported` is more
  than 30 min old.
- **Keep the old `unique_id`s and delete the old blocks in the same edit.**
  The entity id is tied to the `unique_id`, so it stays the same. Two blocks
  with one `unique_id` are a duplicate, and Home Assistant drops one. Do not
  give the trigger block its own `unique_id`: it would be added to each
  sensor's, creating new entities.
- **Trigger on `event_template_reloaded` and `homeassistant` start** as
  well as `time_pattern`, or the sensors sit at unknown until the first
  5-minute mark after a reload.
- **It has to be YAML** (`template:` in configuration.yaml or a package). A
  template helper made in the UI cannot have triggers.
- **Check it after loading.** In Developer Tools → Template:
  ```
  {% set s = states.sensor.janebedroomtemp %}
  {{ s.state }} | {{ ((now() - s.last_reported).total_seconds() / 60) | round(1) }} min
  ```
  The age must reset to under 5 min every 5 min. The first attempt here sat
  at `unavailable` for 80 min without ever rewriting, and every room fell
  back to return air.
- `default_entity_id` is only used the first time a `unique_id` is seen;
  after that the entity registry keeps the id it already has. A typo in an
  entity id is skipped silently. The bedroom sat on return air from
  31 Oct to 3 Nov because of one.

A sensor that publishes on every update anyway (an ESPHome BME680, for
example) needs none of this.

**The indoor units have the same 30-minute problem.**
`remote_temperature_timeout: 30min` in `esphome/common/cn105.yaml` drops the
room temperature if no new value arrives in that time. Home Assistant only
sends ESPHome a sensor value when it changes, so a rewritten but unchanged
value does not count. When the room holds steady for 30 min, the unit
switches back to its own return-air sensor. Seen on the office unit on
3 Nov: the TRV last changed at 15:02:20 and the unit's reading switched at
15:32:25. Not yet fixed; raising the timeout is the likely fix.

## Schedules and away

Each room follows a weekly schedule set by the person whose room it is. Add
the card to a dashboard; the integration serves it, so there is nothing to
install and no resource to add:

```yaml
type: custom:multisplit-schedule-card
# entities: [climate.sam_s_bedroom]   # optional; every room when left out
```

<img src="docs/images/schedule-card.png" alt="The schedule card for the living room: a line per day, Monday to Sunday, with marks at 18°, 20°, 21.5° and 22°, coloured from slate for setbacks to amber for comfort" width="460">

It shows one line per day, Monday to Sunday. A mark on a line sets the room's
target from that time until the next mark, across midnight and round the week
— a single mark on Monday at 07:00 means that temperature all week.

- **On a phone**, the lines are an overview: tap a day to open it as a list,
  where each mark has a time field, − and + for the temperature, and × to
  remove it, with *Add mark*, ‹ › to step through the week, and copy to the
  weekdays, the weekend or every day. Swiping over the card scrolls the page
  and never adds a mark.
- **With a mouse**, click a line to drop a mark there, drag a mark to move it
  (in 15-minute steps), or click a day's name for the same list.
- **With a keyboard**, a focused mark moves with ← →, changes temperature with
  ↑ ↓, opens its day with Enter, and is removed with Delete.

Changes are kept until **Save schedule**; *Discard changes* drops them.

**Who may edit.** A room's owners may edit that room; administrators may edit
every room. A room with no owner is admins-only, and everyone else sees the
schedule read-only. Owners are set per room in the questionnaire's rooms list —
in Home Assistant, Configure → Rooms → *Schedule owner* — as a Home Assistant
user name or id, or a list for a shared room:

```yaml
- key: sam
  # …
  owner: sam
- key: bedroom
  # …
  owner: [Alex, Sam]
```

**Guardrails.** Every mark must sit inside the room's `min_target` and
`max_target` (by default the group's setpoint range), and no setting may last
less than `min_block_minutes` (default 30), measured mark to mark, wrapping the
week. The card flags a problem as you make it and will not save; the
integration checks again, so a service call or automation cannot get round
them either. A thermostat turned by hand is held to the same range.

**What wins.** Most specific first:

0. **frost protection** — a room below `frost_below` (7°) is heated until
   `frost_release` (10°), above everything that follows and also above things
   that are not targets at all: a room switched off, a stale sensor, a
   lockout, the season, another room on the same outdoor unit wanting cool.
   The unit is asked for its lowest setpoint and stopped by the release
   threshold. A room switched off is turned off again when it is released.
1. **turned by hand** — the room's thermostat; holds until the schedule next
   changes;
2. **away** — the house-wide switch, then the room's own away: its *away*
   preset, or its `schedule_entity` being off;
3. **the room's schedule**;
4. **the default target**, for a room with no schedule yet.

**Away.** `switch.multi_split_away` sets every room to the away target. Flip
it from the card, the dashboard or a presence automation; it survives
restarts. Switching it either way clears manual overrides, so a tweak from the
morning does not hold one room warm all the time the house is empty. A room
turned up while away still heats — someone home early is not left cold.

**One room away.** Each room's thermostat has the presets *home* and *away*,
so one room can be set away with Home Assistant's own service — from a
presence automation, a voice assistant or any thermostat card:

```yaml
action: climate.set_preset_mode
target:
  entity_id: climate.sam
data:
  preset_mode: away
```

`multisplit.set_away` does the same for several rooms at once, optionally
until a time, after which they come back by themselves; with no room it sets
the whole house. The house switch wins: while it is on every room shows
*away*, and a room cannot be set back to *home* on its own.

While away — house or room — a room heats at the setback and is never
cooled: the comfort band reaches to the top of the setpoint range, so an
empty house is not cooled down to 18° on a warm day.

Schedules and the away state are kept in Home Assistant's storage
(`.storage/multisplit.state`), so they survive restarts and are in its
backups. The `multisplit.set_schedule` service does the same as the card:

```yaml
action: multisplit.set_schedule
data:
  room: sam
  days: [mon, tue, wed, thu, fri]
  marks:
    - { at: "06:30", temperature: 19.5 }
    - { at: "08:00", temperature: 17 }
    - { at: "16:00", temperature: 20 }
    - { at: "21:00", temperature: 17 }
```

## Solar surplus

Heat is cheapest to make when it is the house's own surplus, and the building
stores it: a room heated to the top of its band in the afternoon needs less
from the grid in the evening. It matters more wherever net metering is being
withdrawn, since exported power is then worth far less than imported.

```yaml
energy:
  surplus_sensor: binary_sensor.exporting_to_grid   # on while exporting; null for none
  settle_minutes: 10
defaults:
  policy:
    solar_boost: 1.0     # degrees into the band while on surplus; 0 turns it off
  intent:
    band: 2.0            # banking needs a band to bank into
```

While the sensor is on, heating aims `solar_boost` above the bottom of the
band, and cooling the same below the top, never past the other end. With the
values above, a room holds 20° on the grid and heats to 21° on surplus.

The rules that keep it safe:

- **Only while one mode is permitted.** Narrowing the band with both heating
  and cooling open would invite the two to fight, so then it declines and says
  why.
- **Settled both ways.** The sensor must hold a state for `settle_minutes`
  before the plan follows it. Banking uses the surplus, so export can stop
  *because* banking started; without the settle the two would oscillate.
- **Unknown is no surplus.** An unavailable sensor, or a restart before the
  sensor has settled, means the plan behaves exactly as it would without this.

It never touches the lockouts, the duty cycle or the minimum run and rest
times. Reasons say when it applies:
`heating — 20.5° against a target of 21° (banking solar: 1° into the band)`,
and `multisplit.explain` shows the surplus state and any change it is waiting
on.

## Room feedback

For whoever runs the system rather than the people in the rooms: how well
each room was kept, what that took, and how well it holds heat. There are
three ways to see it — a dashboard card, a sensor per room, and a report
over the [telemetry](#telemetry) file that can be called as a service or run
from a terminal.

### The room feedback card

```yaml
type: custom:multisplit-room-feedback-card
```

<img src="docs/images/room-feedback-card.png" alt="The room feedback card: three rooms ranked by how long each holds its heat, Office at 40 hours, Living room at 33 and Bedroom at 20, each with a bar and a line comparing it with the best. Bedroom is open, showing 84% in its band, 38% heating, warm-up and cool-down rates, time unserved and with a window open, and a note that it was read through the indoor unit's own sensor. A fourth room is still learning." width="460">

Rooms ranked by how long each holds its heat — the time it takes to lose
about two thirds of its lead over the outdoor temperature, which is the one
figure that compares rooms fairly because the weather has been divided out
of it. Under each room is how it compares with the best one: *loses heat 2×
as fast as Office*. Tap a room for the rest — time in its comfort band, share
of the time heating, warm-up and cool-down rates, heating past target, time
unserved and time with a window open — along with how much resting time the
figure stands on, which sensor it was read from, and anything that makes it
less trustworthy.

Three of the figures in a room's detail need a word of explanation:

- **Past target** — of the time the unit was heating, the share when the
  room was already above the temperature it was heating to. Heat it did not
  need.
- **Unserved** — hours the room wanted one mode while its outdoor unit was
  in the other. Normally zero while every room wants heat.
- **On record** — how many hours of telemetry the figures cover for that
  room in the chosen range. Seven days is 168 hours when nothing is
  missing; less means Home Assistant or the recorder was off for part of
  it, or the telemetry does not go back that far. It is the same for every
  room, more or less, because they are recorded together.

A room without enough resting time yet shows how far along it is instead of
a number. The buttons at the top change the range; the card asks for the
report when it opens and when you press refresh, not continuously.

| Option | |
| --- | --- |
| `days` | the range the card opens on. 7 unless set; `null` for everything on file |
| `rooms` | a list of room keys to show. Every room when left out |
| `title` | the heading. *Room feedback* unless set |

It is served by the integration, like the schedule card, so there is nothing
to install and no resource to add: it is in the card picker as **Multi-split
room feedback**. It reads the `multisplit.room_report` service and changes
nothing.

**Who can see it** is up to Home Assistant, not the card. It has no check of
its own: put it on a dashboard that is admin-only, or on a view whose
visibility is limited to the people who should see it, exactly as for any
other card. The figures do show when rooms are in use, which is the only
reason to restrict it.

### The cool-down rate sensor

`sensor.<room>_cool_down_rate` is how fast the room loses heat while its
unit is off, in °C per hour. It is a property of the room rather than of
the heat pump — insulation, glazing, the door somebody leaves open — and it
needs no power meter: a room that cools twice as fast as its neighbours
costs about twice as much to keep warm.

| | |
| --- | --- |
| **State** | the rate as observed. It moves with the weather: the same room cools faster on a cold night |
| **`per_degree_above_outdoor`** | that rate for each degree the room was above outdoors. **The figure to compare rooms with**, or one room with itself across a season |
| **`time_constant_hours`** | the same thing as a duration: hours for the room to lose about two thirds of its lead over outdoors. Bigger is better |
| **`mean_degrees_above_outdoor`** | how much warmer than outdoors the room was while it was being measured |
| **`hours_observed`** / **`hours_needed`** | how much resting time stands behind the figure, and how much is needed before it is shown |
| **`resting_now`** | whether this cycle is being counted |
| **`unit`**, **`measured_from`** | what the unit was seen doing, and which sensor the temperature came from |

It learns whenever the room's unit is **seen** off — whoever switched it
off, so it works in shadow mode — its window is shut and its temperature can
be trusted. It reads *unknown* until the room has rested for six hours in
total, and older observations fade with a half-life of a week, so it follows
the season and a draught that has been fixed stops being reported. Both
numbers are under **Configure → Advanced → Feedback**. What it has learned is
kept across restarts.

It is a diagnostic sensor, so it sits on the room's device page rather than
on a dashboard by default. To compare rooms, chart the sensors side by side:

```yaml
type: history-graph
hours_to_show: 168
entities:
  - entity: sensor.office_cool_down_rate
  - entity: sensor.bedroom_cool_down_rate
```

That charts the plain rate, which is kept in history. The per-degree figure
is an attribute and deliberately not recorded — it changes a little on every
cycle — so to chart it, wrap it in a template sensor of your own.

### The room report

One line per room, from the telemetry file. In Home Assistant it is the
`multisplit.room_report` service — Developer tools → Actions, pick **Room
report**, and run it:

```yaml
action: multisplit.room_report
data:
  days: 7          # or since: / until:, or nothing for everything on file
  # room: office   # optional; every room when left out
```

It answers with the figures below for each room under `rooms`, plus `notes`
saying what was left out and why, the range covered (`from`, `to`) and how
many records that was. It reads the file in the background and changes
nothing. A room counts as inside its band when it is within the controller's
own deadband of it, and a cool-down figure is left empty until the room has
the resting hours set under Configure → Advanced → Feedback.

From a terminal, with a copy of the repository and the file, the same report
prints as a table:

```bash
python3 tools/room_report.py multisplit-telemetry.jsonl
python3 tools/room_report.py multisplit-telemetry.jsonl --since 2026-12-01 --room office
```

```
room     hours  in band  heating   warm-up  cool-down  per ° above  holds for  past target  unserved  window
-------  -----  -------  -------  --------  ---------  -----------  ---------  -----------  --------  ------
office     168      91%      22%  +0.62°/h    0.35°/h        0.025       40 h           4%     1.5 h   0.3 h
bedroom    168      84%      38%  +0.48°/h    0.60°/h        0.050       20 h           2%     6.0 h   2.1 h
```

| Column | What it is |
| --- | --- |
| **in band** | share of the time the room was inside the comfort band it had been asked for, give or take half a degree |
| **heating** | share of the time its unit was heating. Between two rooms asked for the same thing, the one that needs more is the one that loses more |
| **warm-up** | degrees per hour gained while heating |
| **cool-down** | degrees per hour lost while the unit is off and the window shut |
| **per ° above** | that rate for each degree the room was above outdoors — the figure to compare rooms with, because the weather is divided out |
| **holds for** | the same thing the other way up: hours for the room to lose about two thirds of its lead over outdoors |
| **past target** | share of its heating time spent with the room already above the temperature it was being heated to, by more than the tolerance. Some is by design — a unit is run a little past its target so it can then rest — so compare rooms rather than expecting zero |
| **unserved** | time it wanted one mode while its outdoor unit was in the other, because another room on the same unit had the mode. Zero is normal in a heating season, when every room wants heat; it shows up in spring and autumn, when one room wants cooling while another wants heating |
| **window** | time its window or door sensor read open |

In that example the bedroom loses heat twice as fast as the office, which
is why it needs its unit on nearly twice as much to do slightly worse.

Useful options for the terminal version: `--since` and `--until` for a date
range, `--room` for one room, `--json` for the figures as data,
`--tolerance` for how far outside its band still counts as in it (half a
degree unless told otherwise, where the service uses the deadband), and
`--min-hours` for how much resting time a cool-down figure needs before it
is printed.

### The report in a sensor of your own

The card above is the simple way to put the report on a dashboard. If you
want the figures somewhere a card cannot reach — an automation, a
notification, your own layout — have Home Assistant ask on a timer and keep
the answer in a sensor, in `configuration.yaml`:

```yaml
template:
  - triggers:
      - trigger: time_pattern
        hours: "/6"
      - trigger: event
        event_type: multisplit_room_report_refresh
    actions:
      - action: multisplit.room_report
        data:
          days: 7
        response_variable: report
    sensor:
      - name: Multi-split room report
        unique_id: multisplit_room_report
        state: "{{ report.records }}"
        attributes:
          rooms: "{{ report.rooms }}"
          notes: "{{ report.notes }}"
          covers_from: "{{ report.from }}"
          covers_to: "{{ report.to }}"
```

and then a Markdown card that lays the rooms out as a table:

```yaml
type: markdown
title: Rooms, last 7 days
content: |
  {% set rooms = state_attr('sensor.multi_split_room_report', 'rooms') or [] %}
  | Room | In band | Heating | Warm-up | Cool-down | Holds for | Unserved | Window |
  |:--|--:|--:|--:|--:|--:|--:|--:|
  {% for r in rooms -%}
  | {{ r.room }} | {{ r.in_band_percent }}% | {{ r.heating_percent }}% | {{ r.warm_up_per_hour }} °/h | {{ r.cool_down_per_hour }} °/h | {{ r.time_constant_hours }} h | {{ r.unserved_hours }} h | {{ r.window_hours }} h |
  {% endfor %}

  {% for note in state_attr('sensor.multi_split_room_report', 'notes') or [] %}
  - {{ note }}
  {% endfor %}
```

The sensor fills in at the next six-hourly tick. To fill it at once, fire the
`multisplit_room_report_refresh` event from Developer tools → Events; a
button card that fires the same event makes a refresh button. A figure with
too little behind it shows as `None`.

### What neither can see

- **Energy.** Nothing here knows what a degree cost.
- **The sun.** A resting room warmed through its window reads as one that
  holds heat well. Compare over days, not hours.
- **A room read through its indoor unit's own sensor** reads warm while
  heating and for a few minutes after, which flatters all of its figures.
  The report marks those rooms; give the room a sensor of its own.

Telemetry written before 0.8.6 does not record what the unit was doing, only
what the plan wanted. The report uses the plan for those records if it was
being applied, and leaves that time out if it was not. The sensor is not
affected: it reads the unit directly.

## Telemetry

The overshoot cut-off and the rest period are the only values here that cannot
be reasoned about — they depend on a particular unit's minimum capacity
against a particular room's heat loss. They were measured once by living with
them. Telemetry is what makes measuring them again possible.

### Where it is written

Everything goes in the Home Assistant **configuration directory** — the one
holding `configuration.yaml`. On Home Assistant OS and in the container that
is `/config`; on a core install it is wherever you pointed it, typically
`~/.homeassistant`.

| Path | What |
| --- | --- |
| `multisplit-telemetry.jsonl` | one JSON object per recorded cycle |
| `multisplit-telemetry.jsonl.1` | the previous file, kept on rotation |
| `home-assistant.log` | Home Assistant's own log, including this integration's warnings |

The telemetry filename is configurable but is validated to be a plain
filename — no slashes, no leading dot — so it cannot be made to write outside
the configuration directory, and no `allowlist_external_dirs` entry is needed.

To raise or lower what reaches `home-assistant.log`:

```yaml
logger:
  logs:
    custom_components.multisplit: debug
```

If you have no file access to the box, the **diagnostics download** on the
device page carries the last 120 cycles with their reasons and scores, plus
the observed overshoot points — enough to see what is happening, though not
enough to fit a season's curve.

### What is recorded

Not every tick. Five rooms at a 30 second tick is about 1.8 kB a record and
4.9 MB a day, which would mean any sane file size holds days while the curves
need a season — and almost all of those records are identical.

So a line is written when something changes: a group or room mode, what a room
wants, a target, the divergence from the hardware, a unit seen switching on
or off, the solar surplus (settled or raw), or **a room's temperature
moving more than 0.2 °C** — that last one is what gives a room's coast after
being switched off its resolution, and it is the measurement `fit_curves.py`
needs most. Plus a heartbeat every 15 minutes, so a quiet file means a quiet
system rather than a broken recorder. Each line carries `why_recorded`.

A simulated day comes out at **129 records, 0.13 MB** instead of 2,880 — so
the default 100 MB holds well over a year, twice that counting the rotated
file. Real sensors are noisier than a simulation, so expect more than that,
but not the twenty-fold more that recording every tick would cost.

Recording every tick is still available (`on_change: false`) if you want the
raw stream for a few days.

Each record holds outdoor temperature, the solar surplus (`surplus`, as the
planner used it, and `surplus_reading`, the sensor before settling), and for
each room its target, its comfort band as asked for before any banking
(`intent`), measured temperature, what it wanted, what it was told to do and
why — and, as `unit`, what its unit was actually seen doing, which is not
the same thing in shadow mode or after someone has used the remote. Then:

```bash
python3 tools/fit_curves.py multisplit-telemetry.jsonl
```

That reports, per outdoor band, the overshoot actually permitted when a unit
was stopped, how much further the room **coasted afterwards**, and how long it
took to recover — and prints a suggested curve in questionnaire.yaml's format.

The coast is the number nobody has, and it is the interesting one. If a room
drifts a further 0.4 °C after being stopped at +1.5 °C, the cut-off is 0.4 °C
too late; in mild weather the correction can push it below zero, meaning stop
*before* target because minimum capacity will carry the room past anyway.

There is also a per-room `overshoot` sensor with a measurement state class, so
Home Assistant's own recorder keeps long-term statistics for it with no
further work — the cheapest route to the same curve is that sensor plotted
against outdoor temperature over a season.

Each cycle is also fired as a `multisplit_cycle` event, and the diagnostics
download from the device page carries the configuration as loaded, the recent
cycles with their reasons and scores, and the observed overshoot points.

### Replaying it

```bash
python3 tools/replay.py multisplit-telemetry.jsonl
python3 tools/replay.py multisplit-telemetry.jsonl --outdoor 21.5
python3 tools/replay.py multisplit-telemetry.jsonl --surplus on
```

Feeds recorded cycles back through the planner with the state threaded as the
coordinator does, so a change to the code or the config can be tested against
real history. Unchanged, it reproduces the logged decisions exactly. With one
fact forced — the outdoor temperature, the solar surplus, or
`--freshness availability` — it shows what the planner would have decided
instead: how often each group changes mode, any heat-against-cool conflict,
and any room dropped mid-cycle on a stale sensor.

It is open loop, and honest only because the log was taken in shadow mode: it
shows what the planner would have *asked for*, not how warm the rooms would
then have become.

### Divergence

Each group gets a `divergence` sensor: how many of its units are not set the
way the plan says. In shadow mode that is the entire point — it counts where
this planner disagrees with whatever is currently running the house. A number
that settles near zero means they agree; one that does not is either a bug
here or a behaviour of the old system nobody wrote down. Once writes are
enabled it should sit at zero and only blip when something is changed at the
wall.

## Entities

| Entity | What it is |
| --- | --- |
| `climate.<room>` | the room's comfort intent: a target, auto or off, and the presets home and away. Writes intent, never hardware; turned by hand, it holds until the schedule next changes |
| `sensor.<room>_status` | heating / cooling / waiting / standby / no data, with `reason`, `wants`, `unserved_for_minutes` |
| `sensor.<group>_mode` | heat / cool / off, with `reason`, `scores`, `unserved` |
| `binary_sensor.<group>_<mode>_allowed` | whether the weather permits it, with `reason` |
| `sensor.<room>_overshoot` | measured minus target, with statistics kept — the raw material for refitting the cut-off |
| `sensor.<room>_cool_down_rate` | how fast the room loses heat while its unit is off, in °C per hour, with `per_degree_above_outdoor` and `time_constant_hours`. Diagnostic; unknown until it has seen enough |
| `sensor.<group>_divergence` | how many units are not set the way the plan says |
| `switch.multi_split_away` | away mode for the whole house. The schedule card finds it by itself, whatever it has been renamed to |

The room thermostat offers only **auto** and **off**, not heat and cool. A
room cannot choose heating while the outdoor unit is cooling, so a mode picker
that offers it is wrong at the moment it is drawn. The room says what it wants
to be; the system decides the mode; `hvac_action` reports what is actually
happening.

## Services

| Service | What it does |
| --- | --- |
| `multisplit.room_report` | what the telemetry says about each room over a range — time in band, share heating, warm-up, cool-down, time unserved. Returns a response; `room`, `days` or `since`, `until`, all optional. See [Room feedback](#room-feedback) |
| `multisplit.explain` | everything the system believes right now, and why — including the solar surplus state. Returns a response; `room` narrows it to one room |
| `multisplit.set_schedule` | replace days of a room's weekly schedule (owner or admin): `room`, `days`, and `marks` as a list of `at` and `temperature` |
| `multisplit.set_room_target` | override a room's target: `room`, `temperature`, and optionally `until` |
| `multisplit.set_away` | rooms (or the whole house) to the away setback and back: `away`, optionally `room` and, with rooms, `until` |
| `multisplit.clear_override` | drop a room's override, back to the schedule or default: `room` |
| `multisplit.resume_schedule` | put a room straight back on its schedule: drops its override and takes it out of room away. The house-wide away switch is left alone: `room` |
| `multisplit.export_config` | return the live configuration as commented YAML, for version control or a second installation. Takes nothing and writes nothing |
| `multisplit.import_config` | replace the configuration with the `multisplit.yaml` or `questionnaire.yaml` in the configuration directory, and restart the controller (admin) |
| `multisplit.reload` | restart the controller without restarting Home Assistant (admin) |

The services are registered when Home Assistant starts and stay registered.
Called while the integration is not running — not set up, disabled, or failed
to start — they say so rather than doing nothing.

## How it is put together

```
custom_components/multisplit/
  core/            the decision layer — standard library only, no Home Assistant
    model.py       frozen dataclasses
    planner.py     every decision, as a pure function
    policy.py      what is permitted, and why not
    energy.py      the solar surplus, settled against passing clouds
    schedule.py    a room's week, its guardrails, who may edit it
    config.py      validated mapping → model
  measurement.py   which sensor to believe, and whether to
  comfort.py       override → away → schedule → default
  store.py         schedules and away, kept across restarts
  switch.py        the away switch
  frontend/        the schedule card, served by the integration
  reconciler.py    the only writes to hardware
  coordinator.py   the tick: gather, plan, reconcile
  telemetry.py     one record per cycle, so the curves can be refitted
  config_flow.py   setup and Configure, the questions as forms
  configuration.py the answers in the config entry, the spec on disk
  spec.yaml        the questions as shipped: defaults, nobody's answers
  generate.py      questions → config, shared by the flow and build_config
tools/
  build_config.py  questionnaire → spec.yaml, multisplit.yaml, translations
  fit_curves.py    telemetry → a suggested curve
  replay.py        telemetry → the decisions again, with one fact changed
  room_report.py   telemetry → one line per room: comfort, effort, heat loss
```

The planner decides everything and writes nothing; the reconciler writes
everything and decides nothing. The planner is a pure function — `now` and the
previous state are arguments — so both rooms opposed, a room starved for an
hour, a stale sensor and a unit overshooting in mild weather are all unit
tests that run in microseconds. CI fails the build if anything under `core/`
ever imports Home Assistant.

Because a command is always a complete desired state and the reconciler
re-asserts it every cycle, a unit changed at the wall or one that forgot its
setpoint is corrected within a cycle, and the class of bug where a unit ends
up in the right mode at the wrong temperature cannot be expressed.

## Documents

- [DESIGN-v3.md](DESIGN-v3.md) — the architecture and why it is shaped this way
- [BUILD-v3.md](BUILD-v3.md) — what gets built, in what order
- [HARVEST.md](HARVEST.md) — the measured values, and what is still unanswered
- [CHANGELOG.md](CHANGELOG.md) — what changed in each release, and why
- [ROADMAP.md](ROADMAP.md) — what is planned, and the criteria for 1.0
- [ARCHITECTURE.md](ARCHITECTURE.md) — review of the system this replaces

## Dashboard

[dashboard.yaml](dashboard.yaml) is a complete view using built-in cards: a
tile per room for control, a thermostat dial, a markdown card explaining every
decision, and the outdoor units with their divergence counts.

<img src="docs/images/room-thermostat.png" alt="A room's thermostat dial showing Heating, 21.5° target and 20° measured, with the home and away presets, and beneath it the decision in words: heating up, 20.0° now and aiming for 21.5°, running in home mode" width="460">

The one option worth knowing about is `state_content` on the tiles:

```yaml
state_content:
  - hvac_action
  - current_temperature
```

By default a climate tile shows its hvac **mode**, which here is always
`auto` — deliberately, because a room cannot choose heating while the outdoor
unit is cooling. What you want on the face of the card is `hvac_action`: what
that room's unit is actually doing, which can honestly be `idle` while its
group heats. That is the duty cycle resting the unit, and the markdown card
says which case it is.

## The old card

`multisplit-climate-card.js` belongs to the system this replaces. Its mode
request buttons call a script that no longer exists, so a request sits on
"requested" for ever and can be neither cancelled nor reversed — it is waiting
for an answer from something that has been deleted. There is nothing to
request now: a room that wants the other mode accumulates weight until it
wins.

It is **not** installed by the Marketplace, which only copies
`custom_components/`, and it could not be: the catalog treats a repository as
one category, so a Lovelace card would need a repository of its own. If it is on your system it was copied to
`config/www/` by hand. Remove the card from the dashboard, delete its entry
under Settings → Dashboards → Resources, and delete the file.

## License

MIT. See [LICENSE](LICENSE).
