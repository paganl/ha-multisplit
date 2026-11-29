# Configuration: the entry owns it, YAML seeds it

Status: accepted, 29 Nov 2026. Supersedes the configuration sections of
[BUILD-v3.md](BUILD-v3.md) §0 and §4.

## Why this is being revisited

`questionnaire.yaml` was meant to solve a real problem, and it did: the
configuration needs curves, seconds and entity ids, while a person has
answers like *"it overshot by about a degree and a half, so I powered it
off"*. Holding the question, the answer and the `why` in one file is why
nothing in the Python holds a threshold.

Three things then arrived at the same conclusion from different directions.

1. **It is hard to read.** 607 lines of YAML is not a configuration
   experience. The goal was always to walk someone through setting this up
   with help text and sensible defaults.
2. **The HACS review rejected it** ([hacs/default#14443][pr]). The options
   flow writes `questionnaire.yaml` and `multisplit.yaml` into the
   configuration directory, and rewrites the integration's own
   `translations/en.json` at runtime. Neither is allowed, and both are
   consequences of the file being the live source of truth.
3. **The bugs clustered there.** The groups field populating wrongly, and the
   flow corrupting its own answer by writing the config shape back into the
   questionnaire, were both failures of a YAML textarea acting as a form
   field.

The numbers say the file is barely needed. Of 38 questions, 33 map onto a
native Home Assistant selector — 21 numbers, 4 number-or-null, 4 booleans, 2
entity pickers, 1 dropdown, 1 text. Only five have no good widget: rooms,
groups, two curves and a pair. Those five are exactly the ones rendered as
YAML today, and exactly where the defects were.

## Decision

**The config entry owns the configuration. YAML seeds it and records it, and
is never written by the integration.**

1. **Answers live in a `homeassistant.helpers.storage.Store`**, edited by the
   config and options flows. Nothing is written to the configuration
   directory, ever.
2. **The questionnaire becomes a spec that ships inside the integration**,
   not a file the user edits. For each setting it still holds the question in
   plain words, the `why`, the type, the validation and the default. It is
   read to *build* the flow.
3. **YAML is import-only.** `multisplit.yaml` in the configuration directory
   seeds the entry at first setup, and can be re-imported on demand
   afterwards. It is read, never written. An install with no file is a normal
   install that answers the questions in the UI.
4. **An export renders the live configuration back out** in the same
   commented format `build_config.py` produces today. Seed from a repository,
   tune in the UI, export and commit. Without this the repository silently
   rots into a document that still looks authoritative.
5. **Rooms become config subentries**, each with its own add and reconfigure
   flow. Groups stay on the parent entry: a group is plant, not a
   user-managed item.
6. **Translations ship static.** The question wording is fixed per release,
   so it belongs in `strings.json` generated at build time. Anything genuinely
   dynamic goes through `description_placeholders`.
7. **Ask less.** 17 of the 38 values are `assume`d and have run a live
   installation since 31 October without being measured. A value assumed for
   a month is a default, not a question. Ask for the outdoor sensor, the
   rooms, the groups and the measured duty-cycle numbers; default the rest
   behind an advanced section, each still carrying its `why`.

## Consequences

**Good.** The two review objections disappear, because both were symptoms of
the file being live. The user never sees YAML. The five awkward types stop
being textareas: rooms get a repeating flow, curves get a purpose-built step.
Migrations become possible, since a config entry can be versioned and a file
cannot.

**The cost, stated plainly.** Editing `multisplit.yaml` in a repository stops
changing a running system. That is a real loss for a workflow built on it,
and the export and re-import exist to pay it back. Anyone who wants a
file-driven system now has a two-step loop — import, or edit in the UI and
export — rather than one.

**What does not change.** The planner, the policy, the reconciler and the
coordinator are untouched. This is the outermost layer, which is where every
defect in this project has been.

## Alternatives rejected

- **Keep the file authoritative and stop writing it from the UI.** Honest,
  and it satisfies the review, but it makes the UI read-only and abandons the
  goal of walking someone through setup.
- **Two sources of truth, reconciled.** The file and the entry both live,
  merged on read. This is what the corruption bug already was.
- **Drop the questionnaire entirely and hand-write the flow.** Loses the
  `why` text, which is the most valuable thing in the project, and puts
  thresholds back into Python.

## Open questions

- Whether a group device can be shared across room subentries, given that
  from 2026.8 a device may belong to at most one subentry. If not, groups stay
  wholly on the parent entry, which is the expected outcome.
- Whether re-import should replace the configuration or merge into it.
  Replace is easier to reason about and easier to undo from a repository.
- What an existing 0.7.x install does on upgrade: import silently from the
  file it already has, which is the only migration that needs no user action.

[pr]: https://github.com/hacs/default/pull/14443
