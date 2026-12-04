# Roadmap

What is planned, in order. Each item says why it is here. Most come from live
telemetry since the switch to live control on 31 Oct 2026. Done items move to
[CHANGELOG.md](CHANGELOG.md).

## 1.0.0

1.0 means the behaviour and the configuration format are settled, and the
integration copes with its own failure modes. Criteria:

### Robustness

- **Missing or malformed entities raise a Repairs issue.** A configured entity
  that does not exist is skipped silently today. This has happened three times:
  the window-lockout ids (1 Nov), the bedroom template (31 Oct–3 Nov) and
  `sensor.sensor.bme680_2_temperature` (4 Nov). Reject ids with more than one
  `.` when the config loads. Don't flag anything until Home Assistant has
  finished starting: for the first seconds after a restart every climate entity
  reads as missing.
- **Out-of-range readings are rejected.** A 0.0° reading is accepted today, and
  frost protection then heats. Seen seven times on 1–3 Nov, from failed Evohome
  polls and twice from a unit's own reading. Check both the room-sensor path
  and the return-air path in `measurement.collect`.
- **A run in progress survives a restart.** After a restart, a room heating
  towards its cut-off but inside the resume deadband is left off. Bedroom 3, 3 Nov:
  stopped at 19.8° against a 21.5° cut-off, and not reheated for 2½ hours.
- **The window lockout holds through a Home Assistant restart.** The device's
  lockout cleared when its contact sensor went unavailable during the restart,
  and Bedroom 3 heated for 6 minutes with the window open (1 Nov).
- **A unit that keeps refusing commands is flagged,** instead of being
  rewritten every interval indefinitely.

### Indoor units

- **Room temperature reaches the units reliably.**
  `remote_temperature_timeout: 30min` in `esphome/common/cn105.yaml` drops the
  room temperature once a reading has held steady for 30 minutes, because Home
  Assistant sends ESPHome only changed values. The unit then runs on its own
  return-air sensor. Raise the timeout, and confirm in telemetry.

### Proven in use

- **Two weeks of telemetry with no new finding.** No room heating or stopping
  without a reason.
- **Cooling run live at least once.** The outdoor temperature has stayed
  below the cooling lockout since going live, so the cooling path has not run.
  Either wait for warm weather or do a controlled test with the lockout
  lowered.

## After 1.0

### Room feedback

0.8.6 added a cool-down rate per room and a report over the telemetry. Both
were built in a heating season, and it shows. What they still need, roughly
in order:

- **Both directions.** A heat pump cools too. The cool-down figure only
  counts time when the room is warmer than outdoors, so in a cooling season
  it learns nothing; the report shows the share of time heating, the warm-up
  rate and heating past target, with no cooling equivalents. A resting room
  drifts towards the outdoor temperature at a rate proportional to the gap
  whichever side it is on, so one figure — the time constant — can serve all
  year, with the plain rate reported per direction. The sensor's name stops
  being true in summer and should change with it.
- **Night and day apart.** The sun is the largest thing the figure cannot
  see: in winter it makes a room look better insulated than it is, and in
  summer it is the main thing working against the room and the thing an
  admin most wants to know about. `sun.sun` is enough to split the figure,
  with no new configuration, and the night one is the reliable one.
- **Which way a room faces.** Per room, not per house: an optional "main
  window faces" on the room form. With the sun's position it says when a
  room is likely sunlit, rather than merely that it is daytime.
- **Blinds and shutters.** A window with a roller blind or external sun
  blind does not gain what its facing says it should, and the difference is
  the point of having one. Two cases: a blind Home Assistant knows about (a
  `cover` entity, whose position can be recorded and used), and one it does
  not (a manual blind, which can only be declared as existing — the figure
  then has to be read as "with whatever the blind was doing"). A blind also
  changes heat loss at night, so it matters in both seasons. The report
  should eventually be able to say what a blind is worth: the same room, the
  same sun, blind open against blind closed.
- **Weather beyond the outdoor temperature.** Wind raises heat loss; cloud
  decides whether a sunlit window is actually in sun. An optional weather
  entity, recorded in telemetry. Location needs no question: Home Assistant
  already has it.
- **Energy.** Nothing yet knows what a degree cost. An optional power or
  energy sensor per unit, recorded each cycle, gives energy per degree-hour
  — the fair comparison between rooms — and the cost of overshoot and of an
  open window. Not every make exposes one, so it stays optional.
- **A written review.** The report's figures handed to whichever model the
  admin has set up under Home Assistant's AI Task, local or cloud, to turn
  into findings in plain language. Three rules: the model interprets figures
  the integration computed and never does the arithmetic or reads the raw
  file; it is given derived facts ("south-facing, mostly clear") rather than
  coordinates; and what it writes is advice for the admin, never an input to
  what the controller does.

Each of these belongs in the arithmetic and the telemetry first, and in any
model's prompt second: a figure that has been corrected for the sun can be
checked, and a paragraph that claims to have allowed for it cannot.

### Multi-language support

Dutch first, with English kept. Four layers, in this order:

1. **Home Assistant's own text.** Translation keys for entity names (today
   hard-coded `_attr_name`: Status, Mode, Overshoot, Divergence,
   Multi-split away, *mode* allowed), service descriptions (out of
   `services.yaml` into `strings.json`), and error messages. Then
   `translations/nl.json`. Each user sees their own profile language.
2. **The schedule card.** About 75 strings hard-coded in
   `multisplit-schedule-card.js`; a dictionary per language, chosen from
   `hass.locale.language`. Times and dates already follow Home Assistant's
   locale.
3. **Room status reasons.** The planner returns a reason code with its values
   instead of an English sentence, and the integration renders it. The text
   appears in the house's language (`hass.config.language`), since it is made
   on the server. **Telemetry keeps the codes, untranslated,** so reviews and
   `tools/replay.py` do not depend on the language. This touches every reason
   string and the planner tests, so do it after the 1.0 changes to those
   reasons.
4. **The Configure form.** Generated from `questionnaire.yaml`, about 600 lines
   of questions and explanations; the generator takes them per language.
   Mostly translation work. Lowest priority, since only an admin sees it.

### Smaller items

- **Rooms on away do not bank solar.** Banking raises an away room from 16° to
  17° and heats an empty room (Bedroom 2 and the office, 2 Nov).
- **Hysteresis on what a room wants.** The living room's average sensor moves
  by 0.1° around the deadband edge, producing about 80 telemetry records a
  night that change nothing.
- **Telemetry records rooms switched off,** as off by request, instead of
  leaving them out.
- **One planner pass per cycle.** At a schedule mark, the change and the tick
  can both plan, giving "holding off, only 0s since the last write".

## Parked — radiators and a boiler

A deployment with radiators rather than split units, worked through on
28–29 Nov and parked. No code yet. Recorded because the reasoning cost more
than the conclusions.

**One codebase, not two.** A room with no shared constraint is a group of
one: scoring with a single voter returns what that room wants, inertia has no
rival, aging never fires. Verified by adding a radiator room to a config and
planning against it, with no code change.

**A boiler is a group of a different kind.** A multi-split group forces a
*mode* choice, so serving one room denies another. A boiler forces no choice —
every calling zone is served at once. What it imposes is a **capacity floor**:
fire into one open TRV and it short-cycles. Same plant-minimum physics as the
overshoot that the participation controller already handles, opposite symptom.

**Assume the boiler is on/off until proven otherwise.** Many combi boilers
expose neither OpenTherm nor an EMS bus a third party can reach; external
control is a switched live across two terminals and nothing more. Then the
boiler group is binary rather than modulating, minimum load has to be solved
mechanically as well as in software, and an OpenTherm interface board buys
nothing until the boiler itself is replaced — which is an argument for
choosing an OpenTherm or EMS2 one when that day comes.

**TRVs: direct valve control, over the mesh that already exists.** Sonoff
TRVZB rather than Shelly BLU TRV. Both expose direct valve control, which is
what matters — it leaves every decision with the planner instead of a
thermostat in each valve. But the BLU TRV is Bluetooth and wants a gateway per
valve, so it only wins where there is no Zigbee mesh. The TRVZB needs
Zigbee2MQTT rather than ZHA: `valve_opening_degree` and
`external_temperature_input` are Z2M converter features. Buy one and prove it
before buying a houseful.

**Instrument before buying valves.** A Shelly 1 Gen4 (full size — Mini has no
Add-on support) on the boiler's switched-live contact, a Shelly Plus Add-on,
and DS18B20 probes on flow and return. Run the Gen4 on Wi-Fi: in Zigbee mode a
Gen4 exposes only the switch and its BLE proxy stops. That gives flow, return,
ΔT and burner cycles — most of what an EMS gateway would have — so the cycling
is measured before TRVs make it worse. Same discipline as shadow mode.

**No ESP32, and so no 5 V supply.** It would have had two jobs and has
neither: OpenTherm is out on an on/off boiler, and the Plus Add-on's 1-Wire
bus reads up to five DS18B20 itself. One 240 V feed at the boiler, no USB PSU,
one fewer thing holding firmware. Three things that follow:

- **Shelly 1, not 1PM.** The 1 has a potential-free relay output; Shelly's own
  Gen4 comparison says the 1PM does not. A switched live into a boiler's
  control terminals destroys its board. Check it against the boiler's manual
  anyway — the claim that matters is the boiler's, not the relay's.
- **The Add-on is a separate item**, easy to miss in an order, and Gen4
  support is asserted by Shelly's knowledge base but absent from the Gen2 API
  peripheral list. Treat that as documentation lag, not proof. If a Gen4 will
  not offer it, a Plus 1 or a 1 Gen3 host is listed in both.
- **Its temperature reporting cadence is undocumented** — the published
  thresholds are for the analog and voltmeter inputs, not for 1-Wire. Counting
  burner cycles needs resolution nothing promises, so measure the update rate
  before believing a duty-cycle figure derived from it.

An ESP32 only returns with a modulating boiler, and then as EMS2 or OpenTherm.
Which is one more argument for what the replacement should be.

### What that needs from the integration

- **Rooms actuated by a switch, not a `climate` entity.** The reconciler only
  speaks `climate.*`. A boiler relay and a fan heater are switches.
  `switch.py` today is the away switch, not an actuator.
- **An implicit group of one.** A room must name a group that exists, so five
  radiators need five boilerplate group entries.
- **A capacity-floor rule for a group:** do not fire for less than this much
  demand; once firing, stay on for a minimum run. Mostly the participation
  controller pointed at a boiler, paired with the mechanical half — an
  auto-bypass valve and one radiator left without a TRV.
- **Frost protection that survives direct valve control.** Today's frost path
  assumes the planner can call for heat. With valves held at a commanded
  position and the boiler relay also ours, a stalled planner leaves a
  sometimes-empty building with no heat and nothing to catch it. The TRVZB
  reverts to its internal sensor after two hours without an external
  temperature, but whether that releases a directly commanded valve is
  untested and must not be assumed.

### Unanswered

Zigbee2MQTT or ZHA; how many radiators, and what valve bodies (M30×1.5,
Danfoss RA, Caleffi, Giacomini) are on them; how any heat pump on a separate
circuit is controlled and whether it has a local route; whether an auto-bypass
valve is fitted.
